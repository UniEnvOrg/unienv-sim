"""Assets as users give them, and the lazy handles backends receive.

``Asset.load`` accepts one file, or a mapping from backend keys to hand-tuned files. One
source is canonical: the IR is built from it, and it defines canonical joint / body order,
the kinematics generic nodes and IK rely on, and the state space. Supplied per-backend files
are used verbatim after a consistency check against the canonical IR; everything else is
generated from the IR on first access, through a content-addressed cache.
"""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import asdict, dataclass, replace
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import Iterator, Literal, Mapping, Optional, Sequence, Tuple, Union, TYPE_CHECKING
import warnings

from ..errors import AssetIntegrityError
from ..scene.alternatives import Alternative, Alternatives, OptionRef, Selection, SelectionError, check_override_keys, choose
from ..scene.spec import AssetSourceValue
from . import export_cache
from ._usd_preimport import prepare_usd_import
from ._consistency import compare_cached, compare_features
from .loss_policy import ASSET_RULES, attaches_converted_parts, transport_rules, verbatim_asset, verbatim_composition
from .._quality import Quality, quality_kwargs, simplifier
from .source_selection import (AssetSelection, collision_variant, comparison_source, consumer_keys,
                               diagnostic_fallbacks, dynamics_differences, installed_keys, loss_fallbacks,
                               native_differences)
from ._resources import bind, replace_ir, resolve
from .convert import (AssetError, Diagnostic, ExportResult, LossReport,
                      Role, get_exporter, get_importer)
from .ir import AssetIR, Mesh
from .manifest import AssetManifest, ResolvedAssetSource, _ASSET_SCHEME
from .mesh_options import MeshImport
from .overrides import AssetOverrides, apply_overrides, disables_colliders, merge_overrides

if TYPE_CHECKING:
    from .composition import Composition, CompositionHandle, PartInterface

# Keep historical asset source selectors readable independently of installed plugins.
_BUILTIN_BACKENDS = ("mujoco", "mjx", "mjwarp", "genesis", "isaaclab-newton", "ovphysx", "isaaclab", "blender")
_BUILTIN_FAMILIES = {"mujoco": ("mujoco", "mjx", "mjwarp")}
_FORMATS = {"xml": "mjcf", "mjcf": "mjcf", "urdf": "urdf+glb", "glb": "gltf", "gltf": "gltf",
            "usd": "usd", "usda": "usd", "usdc": "usd", "usdz": "usd", "json": "ir-json", "urdf-glb": "urdf+glb"}


def _discover():
    from ..plugins import registry

    installed = registry.backends()
    if not installed:
        return _BUILTIN_BACKENDS, _BUILTIN_FAMILIES, {}
    families = {name: list(members) for name, members in _BUILTIN_FAMILIES.items()}
    for name, value in installed.items():
        for family in value.spec.families:
            families.setdefault(family, []).append(name)
    families = {name: tuple(dict.fromkeys(members)) for name, members in families.items()}
    return tuple(dict.fromkeys((*_BUILTIN_BACKENDS, *installed))), families, {name: value.spec for name, value in installed.items()}


def _resolve_ref(uri, scheme, package):
    from ..plugins._metadata import installed_entries

    entries = installed_entries("unienv_sim.asset_resolvers")
    matches = [entry for entry in entries if entry.name == scheme]
    if not matches:
        installed = ", ".join(sorted({entry.name for entry in entries})) or "(none)"
        raise AssetError(f"Unknown asset scheme {scheme!r}. Installed schemes: {installed}")
    if len(matches) > 1:
        raise AssetError(f"Multiple asset resolvers installed for scheme {scheme!r}")
    result = matches[0].load()(uri, package)
    return result if isinstance(result, ResolvedAssetSource) else ResolvedAssetSource(Path(result) / "manifest.json")


def _format(path):
    suffix = path.suffix.lower()[1:]
    return _FORMATS.get(suffix, suffix)


def _read(path, *, cached=False, mesh=None, manifest=None):
    if _format(path) == "usd":
        prepare_usd_import()
    if _format(path) == "ir-json":
        from .exporters.ir_json import read

        return read(path)
    importer = get_importer(path.suffix.lower().lstrip("."))
    if path.suffix.lower() == ".urdf" and manifest is not None and manifest.urdf_mesh_axes == "urdf":
        from .importers.urdf import URDFImporter

        if not isinstance(importer, URDFImporter):
            raise AssetError("The selected URDF importer does not support urdf_mesh_axes")
        return importer.load(path, mesh_axes_in_urdf=True)
    if cached and _format(path) == "mjcf":
        from .importers.mjcf import MJCFImporter

        if type(importer) is MJCFImporter:
            if manifest is not None and manifest.physics and 'compliance' not in manifest.physics:
                return importer.load(path, material_defaults=True)
            from ._import_cache import load_mjcf

            return load_mjcf(importer, path)
    if mesh is not None:
        from .importers.mesh import MeshImporter

        if isinstance(importer, MeshImporter):
            return importer.load(path, mesh=mesh)
    return importer.load(path)


def _package_physics(ir, physics, source, mesh):
    """Distinguish missing mass from authored mass with a computed tensor."""
    from ..physics.materials import apply_physics

    # USD explicitly identifies default-density inference by prim; a prim with
    # authored mass/density but no inertia also has source='computed', with a
    # different diagnostic. glTF can report a scene path rather than a link.
    missing = {d.element for d in source.diagnostics if d.code == 'COLLISION_INERTIA_DERIVED'}
    fmt = ir.provenance.source_format if ir.provenance else None
    loose = (any(d.code in ('MESH_INERTIA_DERIVED', 'MESH_INERTIA_CONVEX_HULL') for d in source.diagnostics)
             and (mesh is None or mesh.mass is None and mesh.density is None))
    implicit = {l.name for l in ir.links if l.inertial and l.inertial.source == 'computed' and (
        fmt in ('urdf', 'mjcf') or loose or (fmt in ('glb', 'gltf') and missing)
        or (fmt == 'usd' and l.source and l.source.element_path in missing))}
    return apply_physics(ir, physics, implicit_mass=implicit)


def _missing_native_texture(source):
    # A portable reader can recover a missing map as base color. A native
    # loader need not recover the same way, so don't return the broken file.
    return any(d.code == "TEXTURE_NOT_FOUND" for d in source.diagnostics)


def _merge_source(result, source):
    if source is None:
        return result
    return replace(result, loss=LossReport((*source.loss.entries, *result.loss.entries)),
                   diagnostics=(*source.diagnostics, *result.diagnostics))


def _transported_part_ir(canonical, actual):
    """Native USD structure, with the same portable drive data as a standalone Isaac build."""
    from .composition import at_default_keyframe

    links = {link.name: link for link in actual.links}
    joints = {j.name: j for j in actual.joints}
    if (actual.root != canonical.root or links.keys() != {l.name for l in canonical.links}
            or joints.keys() != {j.name for j in canonical.joints}):
        return actual  # The native check reports the topology error.

    # Move loaded USD links to the portable reference coordinates without
    # moving the actual joint axes or replacing the native FK function.
    from ..state.kinematics import joint_motion_pose
    from .importers.primitives import compose_pose

    def transport(j):
        got = joints[j.name]
        if (j.type, j.parent, j.child) != (got.type, got.parent, got.child):
            return got
        bounds = got.limits
        if j.limits is not None:
            from .ir import JointLimits

            bounds = replace(bounds or JointLimits(-float("inf"), float("inf")), effort=j.limits.effort,
                             velocity=j.limits.velocity, planning_velocity=j.limits.planning_velocity)
        origin = (compose_pose(got.origin, joint_motion_pose(got, j.default_position))
                  if j.type in {"continuous", "revolute", "prismatic"} else got.origin)
        return replace(got, origin=origin, default_position=j.default_position, limits=bounds,
                       damping=j.damping, friction=j.friction, armature=j.armature)

    return at_default_keyframe(replace_ir(actual, links=tuple(links[l.name] for l in canonical.links),
        joints=tuple(map(transport, canonical.joints)), actuators=canonical.actuators,
        couplings=canonical.couplings, tendons=canonical.tendons, keyframes=canonical.keyframes,
        default_keyframe=canonical.default_keyframe, controllers=canonical.controllers))


def _package_ir(ir, manifest):
    """Decorate an imported part without changing the source/import cache."""
    if manifest is None or not manifest.controllers:
        return ir
    from ._controllers import controller_defaults
    from .ir import SCALAR_JOINT_TYPES

    joints = {j.name for j in ir.joints if j.type in SCALAR_JOINT_TYPES}
    frames = {f.name for f in ir.frames} | (set(manifest.interface.frames) if manifest.interface else set())
    return replace_ir(ir, controllers=controller_defaults({**ir.controllers, **manifest.controllers},
                      links={l.name for l in ir.links} | frames, joints=joints))


@dataclass(frozen=True)
class ConsistencyReport:
    """Result of checking a supplied per-backend file against the canonical IR (names, tree structure,
    forward kinematics at random configurations, joint limits, and inertia for physics files)."""
    key: str
    ok: bool
    problems: Tuple[str, ...] = ()
    collision_variant: Mapping | None = None
    native_differences: Tuple[str, ...] = ()


class Asset:
    """A robot or object asset with its canonical IR and optional per-backend files.

    Use ``Asset(ir)`` for a programmatically authored IR or ``Asset.load`` for files.
    """

    def __init__(self, ir: AssetIR, *, overrides: Optional[AssetOverrides] = None):
        self._initialize(ir, overrides, _discover())

    def _initialize(self, ir, overrides, discovery):
        self._canonical_ir = ir
        self._overrides = overrides or AssetOverrides()
        self._sources = {}
        self._supplied = False
        self._canonical = "*"
        self._canonical_option = None
        self._canonical_path = None
        self._alternative_imports = {}
        self._alternative_checks = {}
        self._strict = True
        self._body_map = {}
        self._joint_map = {}
        self._reports = {}
        self._imports = {}
        self._diagnostics = ()
        self._repair = self._mesh = None
        self._known, self._families, self._backends = discovery
        self._explicit_backends = None
        self._strict_sources = {}
        self.physics_provenance = MappingProxyType({})
        self._manifest = None
        self._alias_manifest = None
        self._interface = self._composition = None
        self._composition_names = MappingProxyType({})
        self._replaying_composition = False
        self._recorded_package = self._recorded_sources = None

    @classmethod
    def compose(cls, c: Composition, *, name: str, overrides: AssetOverrides | None = None) -> Asset:
        """Compose existing assets into one canonical entity, without loading any simulator."""
        from .composition import graft

        ir, names = graft(c, {part: asset.ir for part, asset in c.parts.items()})
        asset = cls(replace_ir(ir, name=name), overrides=overrides)
        asset._interface, asset._composition = c.interface, c
        asset._composition_names = MappingProxyType(names)
        asset._sources, asset._supplied, asset._strict = dict(c.sources), bool(c.sources), c.strict
        for key, value in asset._sources.items():
            if isinstance(value, Alternatives):
                asset._sources[key] = replace(value, options=tuple(
                    replace(option, value=Path(option.value).expanduser().absolute()) for option in value.options))
            else:
                path = asset._sources[key] = Path(value).expanduser().resolve()
                asset._imports[key] = asset._alternative_imports[path] = _read(path, cached=True)
        return asset

    @classmethod
    def load(
        cls,
        source: Union[AssetSourceValue, Mapping[str, AssetSourceValue], ResolvedAssetSource],
        *,
        canonical: str = "*",
        canonical_option: Optional[OptionRef] = None,
        strict: bool = True,
        strict_sources: Optional[Mapping[str, bool]] = None,
        joint_map: Optional[Mapping[str, Mapping[str, str]]] = None,
        body_map: Optional[Mapping[str, Mapping[str, str]]] = None,
        overrides: Optional[AssetOverrides] = None,
        name: Optional[str] = None,
        known_backends: Optional[Sequence[str]] = None,
        repair: Optional[Literal["inertia"]] = None,
        mesh: Optional[MeshImport] = None,
    ) -> "Asset":
        """Load a single canonical file or a mapping of verbatim backend files.

        Keys are a backend, family, or ``*``, optionally suffixed with ``:physics``
        or ``:render``. ``canonical`` must name a source (defaults to ``*``).
        A source may be ranked ``Alternatives`` of paths. Its highest priority option
        sets the canonical IR when in the canonical slot, unless ``canonical_option``
        names a different option. Consumer overrides never change the canonical IR.
        Maps are keyed by source key and translate native names to canonical names.
        In strict mode, uncheckable or inconsistent supplied files are errors.
        A backend physics key with ``strict_sources[key] = False`` can replace
        the collision geometry. Conversions preserve canonical dynamics; native
        files keep their dynamics and report any differences as approximations.
        ``repair="inertia"`` opts the canonical IR into collision-based repair.
        ``mesh=MeshImport(...)`` applies an explicit scale, up axis, collision
        recipe and mass or density to every loose mesh in these sources.
        Hand-tuned supplied files are compared as authored and not rewritten.
        Eligible MJCF files reuse a disposable on-disk import cache validated
        against their local dependencies. Set ``UNIENV_SIM_DISABLE_IMPORT_CACHE=1``
        to force a native read. A top-level URI delegates to the installed
        ``unienv_sim.asset_resolvers`` entry point named by its scheme. The
        resolver returns a local directory containing ``manifest.json``, or a
        ``ResolvedAssetSource`` with verified package identity.
        """
        if mesh is not None and not isinstance(mesh, MeshImport):
            raise TypeError("mesh must be a MeshImport")
        if repair not in (None, "inertia"):
            raise ValueError(f"Unknown asset repair option {repair!r}")
        manifest = None
        if (isinstance(source, str) and (match := _ASSET_SCHEME.match(source))
                and not Path(source).drive and not Path(source).exists()):
            source = _resolve_ref(source, match[1].lower(), None)
        options = {"canonical": canonical, "canonical_option": canonical_option, "strict": strict,
                   "strict_sources": strict_sources, "joint_map": joint_map, "body_map": body_map,
                   "overrides": overrides, "name": name, "known_backends": known_backends, "repair": repair, "mesh": mesh}
        if isinstance(source, ResolvedAssetSource) and source.retry is not None:
            stamp = source.stamp()
            if stamp is not None:
                try:
                    return cls.load(replace(source, retry=None), **options)
                except (AssetError, OSError, ValueError):
                    if source.stamp() == stamp:
                        raise
            return cls.load(replace(source.retry(), retry=None), **options)
        if isinstance(source, (str, Path, ResolvedAssetSource)):
            verified = source.package if isinstance(source, ResolvedAssetSource) else None
            candidate = source.manifest_path if isinstance(source, ResolvedAssetSource) else Path(source).expanduser()
            if candidate.name == "manifest.json" or candidate.is_dir():
                from .manifest import read_manifest

                manifest = read_manifest(candidate)
                if isinstance(source, ResolvedAssetSource):
                    manifest = replace(manifest, resolved_digest=source.digest, resolved_licenses=source.licenses)
                else:
                    manifest = manifest.with_local_provenance()
                if verified is not None:
                    manifest = replace(manifest, package=MappingProxyType({**(manifest.package or {}), **verified}))
                if manifest.alias is not None:
                    pin = manifest.alias["of"]
                    with source.context() if isinstance(source, ResolvedAssetSource) else nullcontext():
                        target = (_resolve_ref(pin, "hf", None) if pin.startswith("hf://")
                                  else ResolvedAssetSource(manifest.path.parent / pin))
                        if read_manifest(target.manifest_path).alias is not None:
                            raise AssetError("Alias chains are not supported")
                        result = cls.load(target, **options)
                    # Keep target-relative paths and source hashes. Record/replay the alias, not the target.
                    result._alias_manifest = manifest
                    package = {**(manifest.package or {}), "alias_of": pin}
                    result._manifest = replace(result.manifest, package=MappingProxyType(package),
                                               resolved_digest=manifest.resolved_digest,
                                               resolved_licenses=manifest.resolved_licenses,
                                               local_provenance=manifest.local_provenance)
                    return result
                if manifest.composition is not None:
                    import json

                    from .composition import _from_document

                    form = json.loads(manifest.composition.read_text(encoding="utf-8"))
                    with source.context() if isinstance(source, ResolvedAssetSource) else nullcontext():
                        recipe = _from_document(form.get("composition", form))
                    recipe = replace(recipe, interface=manifest.interface or recipe.interface, sources=manifest.sources)
                    patches = AssetOverrides.from_dict(form["overrides"]) if "overrides" in form else None
                    result = cls.compose(recipe, name=name or manifest.name or form.get("name") or recipe.root,
                                         overrides=merge_overrides(patches or AssetOverrides(), overrides) if overrides else patches)
                    result._manifest, result._strict_sources = manifest, {**manifest.strict, **(strict_sources or {})}
                    return result
                source, canonical = manifest.sources, manifest.canonical
                canonical_option = manifest.canonical_option if canonical_option is None else canonical_option
                strict_sources = {**manifest.strict, **(strict_sources or {})}
                name = name if name is not None else manifest.name
        known, families, backends = _discover()
        if known_backends is not None:
            known = tuple(known_backends)
        allowed = set(known) | set(families) | {"*"}
        supplied = isinstance(source, (Mapping, Alternatives))
        sources = dict(source) if isinstance(source, Mapping) else {"*": source}
        selectors = installed_keys(backends)
        if "isaaclab" in known:
            selectors.update(("isaaclab", "isaaclab:physics", "isaaclab:render", "isaaclab.rtx"))
        variants = {k for k in selectors if "." in k}
        allowed.update(variants)
        for key in sources:
            base, _, role = key.partition(":") if isinstance(key, str) else (None, "", "")
            if base not in allowed or (base != key and (base in variants or role not in ("physics", "render"))):
                raise ValueError(f"Invalid asset source key {key!r}. Known backends: {', '.join(sorted(known))}; "
                                 f"families: {', '.join(sorted(families))}; fallback: *; roles: physics, render")
        strict_sources = dict(strict_sources or {})
        if strict_sources.keys() - sources.keys() or any(type(value) is not bool for value in strict_sources.values()):
            raise ValueError("strict_sources must map known source keys to booleans")
        if canonical not in sources:
            raise ValueError(f"Canonical key {canonical!r} not found; select one of: {', '.join(sources)}")
        def normalize(value):
            if isinstance(value, Alternatives):
                check_override_keys(value, selectors, what="asset source alternatives")
                return replace(value, options=tuple(replace(o, value=normalize_path(o.value)) for o in value.options))
            return normalize_path(value)

        def normalize_path(value):
            if not isinstance(value, (str, Path)):
                raise TypeError(f"Expected an asset path, got {value!r}")
            # Do not resolve symlinks or inspect a later option until it is tried.
            return Path(value).expanduser().absolute()

        sources = {k: normalize(p) for k, p in sources.items()}
        seed = sources[canonical]
        if isinstance(seed, Alternatives):
            pinned = seed.index(canonical_option) if canonical_option is not None else seed.ranked()[0]
            canonical_path = seed.options[pinned].value.resolve()
        else:
            if canonical_option is not None:
                raise ValueError("canonical_option requires Alternatives at the canonical source key")
            canonical_path = seed.resolve()
        maps = ({k: dict(v) for k, v in (joint_map or {}).items()}, {k: dict(v) for k, v in (body_map or {}).items()})
        unknown = (maps[0].keys() | maps[1].keys()) - sources.keys()
        if unknown:
            raise ValueError(f"Unknown source keys in name maps: {', '.join(sorted(unknown))}")
        if mesh is not None:
            from .importers.mesh import MeshImporter

            if not any(_format(path) in MeshImporter.formats for seed in sources.values()
                       for path in ((o.value for o in seed.options) if isinstance(seed, Alternatives) else (seed,))):
                raise ValueError("MeshImport requires a loose mesh source")
        imported = _read(canonical_path, cached=True, mesh=mesh, manifest=manifest)
        ir = replace_ir(imported.ir, name=name) if name is not None else imported.ir
        ir = _package_ir(ir, manifest)
        provenance = {}
        if manifest and manifest.physics:
            ir, provenance = _package_physics(ir, manifest.physics, imported, mesh)
        canonical_ir, repairs = ir, ()
        if repair == "inertia":
            from .repair import repair_inertia

            canonical_ir, repairs = repair_inertia(ir)
        if cls is Asset:
            asset = cls.__new__(cls)
            asset._initialize(canonical_ir, overrides, (known, families, backends))
        else:
            # Preserve the constructor hook for subclasses overriding it.
            asset = cls(canonical_ir, overrides=overrides)
            asset._known, asset._families, asset._backends = known, families, backends
        asset.physics_provenance = MappingProxyType(provenance)
        asset._repair, asset._mesh = repair, mesh
        asset._manifest, asset._strict_sources = manifest, strict_sources
        if manifest is not None and manifest.interface is not None:
            from .composition import _validate_interface

            _validate_interface(ir.name, manifest.interface, canonical_ir)
            asset._interface = manifest.interface
        asset._sources, asset._supplied, asset._canonical, asset._strict = sources, supplied, canonical, strict
        asset._canonical_path, asset._canonical_option = canonical_path, canonical_option
        asset._alternative_imports[canonical_path] = imported
        asset._joint_map, asset._body_map = maps
        asset._explicit_backends = known if known_backends is not None else None
        asset._diagnostics = (*imported.diagnostics, *repairs)
        asset._imports[canonical] = imported
        for key, path in sources.items():
            if not supplied:
                break
            if isinstance(path, Alternatives):
                continue
            path = sources[key] = path.resolve()
            try:
                result = asset._alternative_imports.get(path)
                if result is None:
                    result = asset._alternative_imports[path] = _read(path, cached=True, mesh=mesh, manifest=manifest)
                asset._imports[key] = result
                joint_names, body_names = maps[0].get(key), maps[1].get(key)
                # Both slots already share the same authoritative parse. Still
                # run the full check whenever aliases might change that identity.
                render_only = key.endswith(":render") or "." in key
                actual = result.ir
                usd_transport = not render_only and _format(path) == "usd" and any(
                    attaches_converted_parts(backend, "physics", "usd")
                    for backend in (key.partition(":")[0], *families.get(key.partition(":")[0], ())))
                if (render_only or usd_transport) and path != canonical_path:
                    actual, joint_names = comparison_source(ir, actual, joint_names or {}, body_names or {}, render_only=render_only)
                if usd_transport and path != canonical_path:
                    from ._rename import rename_ir

                    actual = _transported_part_ir(ir, rename_ir(actual, joint_names or {}, body_names or {}))
                    joint_names = body_names = None
                problems = (compare_cached(ir, actual, joint_names, body_names, physics=not render_only)
                            if path != canonical_path or joint_names or body_names else ())
            except (AssetError, OSError) as exc:
                if isinstance(exc, AssetError) and exc.diagnostics:
                    detail = "; ".join(str(d) for d in exc.diagnostics)
                else:
                    detail = str(exc) or "asset could not be read"
                problems = (f"could not check supplied asset: {detail}",)
            asset._reports[key] = ConsistencyReport(key, not problems, problems)
            if problems:
                required = strict_sources.get(key, strict)
                diagnostic = Diagnostic("error" if required else "warning", "ASSET_INCONSISTENT",
                                        f"{key}: {'; '.join(problems)}", str(path))
                if required:
                    raise AssetError(f"Asset {ir.name!r} has an inconsistent supplied file", (diagnostic,))
                asset._diagnostics += (diagnostic,)
                warnings.warn(str(diagnostic), UserWarning, stacklevel=2)
        return asset

    @property
    def mesh_options(self) -> Optional[MeshImport]:
        return self._mesh

    @property
    def manifest(self):
        """Validated sources-only manifest (or None for directly supplied files)."""
        return self._manifest

    @property
    def composition(self) -> Composition | None:
        return self._composition

    @property
    def composition_names(self):
        """Canonical name to (immediate part ID, name in that part)."""
        return self._composition_names

    @property
    def interface(self) -> PartInterface | None:
        return self._interface

    @property
    def name(self) -> str:
        return self._canonical_ir.name

    @cached_property
    def _patched(self):
        if self._overrides == AssetOverrides():
            return self._canonical_ir, ()
        patched, diagnostics = apply_overrides(self._canonical_ir, self._overrides)
        if hasattr(self._canonical_ir, "_bundle_paths"):
            bind(patched, self._canonical_ir._bundle_paths)
        return patched, diagnostics

    @property
    def intrinsic_scale(self) -> float:
        """Uniform package scale, applied together with ObjectSpec.scale at scene freeze."""
        return self._alias_manifest.alias["scale"] if self._alias_manifest else 1.

    @property
    def intrinsic_mass(self) -> float | None:
        """Listing mass in kg, used only when ObjectSpec.mass is not specified."""
        return self._alias_manifest.alias.get("mass") if self._alias_manifest else None

    @property
    def intrinsic_ir(self) -> AssetIR:
        """IR at package size and mass for inspections outside a scene."""
        return self._at_package_size(self.ir)

    def _at_package_size(self, ir):
        from .scaling import scale_ir

        ir = scale_ir(ir, self.intrinsic_scale, preserve_density=True)
        if self.intrinsic_mass is None:
            return ir
        total = sum(link.inertial.mass for link in ir.links if link.inertial)
        if total <= 0:
            raise ValueError("An alias mass requires positive target inertia")
        ratio = self.intrinsic_mass / total

        def adjusted(link):
            i = link.inertial
            if i is None:
                return link
            return replace(link, inertial=replace(i, mass=i.mass * ratio, inertia=tuple(v * ratio for v in i.inertia)))

        return replace_ir(ir, links=tuple(map(adjusted, ir.links)))

    @property
    def ir(self) -> AssetIR:
        """Canonical IR with build-time overrides applied on first access."""
        return self._patched[0]

    @staticmethod
    def actuators(asset_ref, **load_options):
        """Inspect canonical authored drive coordinates without binding a simulator.

        Accepts the same reference as :meth:`load`, or an already loaded Asset.
        The returned sequence exposes available omission/conversion diagnostics.
        """
        from .actuators import ActuatorDiscovery, describe_actuators

        asset = asset_ref if isinstance(asset_ref, Asset) else Asset.load(asset_ref, **load_options)

        def omissions(source):
            covered = {d.source.element_path for d in (*source.ir.fixed_sum_drives, *source.ir.spatial_tendon_drives)
                       if d.source is not None}
            def concerns_drive(d):
                element = d.element or ''
                if d.code == 'URDF_EXTENSION_IGNORED':
                    tag = element.rsplit('/', 1)[-1].split('[', 1)[0]
                    return tag in {'transmission', 'ros2_control'}
                return (d.code == 'UNSUPPORTED_ELEMENT' and d.element not in covered
                        and ('actuator' in element.lower() or 'actuator' in d.message.lower()))

            diagnostics = tuple(d for d in source.diagnostics if concerns_drive(d))
            if source.composition is None:
                return diagnostics
            return (*diagnostics, *(d for part in source.composition.parts.values() for d in omissions(part)))
        return ActuatorDiscovery(describe_actuators(asset.ir), omissions(asset))

    @property
    def overrides(self) -> AssetOverrides:
        return self._overrides

    @property
    def diagnostics(self) -> Tuple[Diagnostic, ...]:
        return (*self._diagnostics, *self._patched[1])

    def export(self, target: str, out_dir: Union[str, Path], *, role: Optional[Role] = None,
               visual_quality: Quality = "lossless", collision_quality: Quality = "lossless",
               proxy_visuals: bool = False, static: bool = False) -> ExportResult:
        """Export the canonical IR with build-time overrides (never a hand-tuned source)."""
        options = quality_kwargs(visual_quality, collision_quality, static=static)
        if options or proxy_visuals:
            simplifier(visual_quality, collision_quality, proxy_visuals)
        if proxy_visuals:
            options["proxy_visuals"] = True
        result = get_exporter(target).export(self.ir, Path(out_dir), role=role, **options)
        canonical = self._imports.get(self._canonical)
        loss = result.loss
        if canonical is not None:
            mesh_source = self.ir.provenance is not None and self.ir.provenance.mesh is not None
            source_losses = tuple(entry for entry in canonical.loss.entries if mesh_source or entry.feature == "joint_spring")
            loss = LossReport((*source_losses, *loss.entries))
        return replace(result, loss=loss, diagnostics=(*self.diagnostics, *result.diagnostics))

    def with_overrides(self, overrides: AssetOverrides) -> "Asset":
        """A new asset sharing the same sources and consistency reports."""
        from copy import copy

        asset = copy(self)
        asset.__dict__.pop("_patched", None)
        asset._overrides = merge_overrides(self._overrides, overrides)
        return asset

    def _with_programmatic_inertia(self):
        """Return the portable physics input for an IR with no authored files."""
        ir = self._canonical_ir
        if self._sources or self._composition is not None or ir.deformable_rest is not None:
            return self
        from copy import copy
        from .importers.primitives import Findings
        from .repair import derive_missing_inertia

        path = Path(ir.provenance.source_path) if ir.provenance else Path('<programmatic asset>')
        findings = Findings(path)
        # Match the MJCF synthetic world convention; it is not a rigid body.
        skip = {'world'} if ir.root == 'world' else set()
        if self.overrides.links:
            # A complete static override defines an inertial without a baseline.
            # Do not supply a collider COM to a caller-authored tensor.
            skip.update(link.name for link in self.ir.links if link.inertial is not None)
        derived = derive_missing_inertia(ir, findings, skip=skip)
        if derived is ir:
            return self
        asset = copy(self)
        asset.__dict__.pop('_patched', None)
        asset._canonical_ir = derived
        source = findings.result(derived)
        asset._imports = {**self._imports, self._canonical: source}
        asset._diagnostics = (*self._diagnostics, *source.diagnostics)
        return asset

    def to_dict(self) -> dict:
        from ..scene._codec import encode

        form = {"name": self.name, "overrides": self.overrides.to_dict()}
        package = self._manifest.package if self._manifest is not None else self._recorded_package
        ref = package.get("ref") if package is not None else None
        if ref is not None:
            form.update(ref=ref, package=dict(package))
        if self._composition is not None:
            from .composition import _document, _state_layout

            sources = self.sources
            if self._recorded_sources is not None:
                sources = self._recorded_sources
            elif ref is not None and sources:
                root = self._manifest.path.parent
                sources = {key: (replace(value, options=tuple(replace(o, value=o.value.relative_to(root))
                                                              for o in value.options))
                                 if isinstance(value, Alternatives) else value.relative_to(root))
                           for key, value in sources.items()}
            form["composition"] = _document(replace(self._composition, sources=sources))
            form["composition_layout"] = _state_layout(self.ir)
            if self._strict_sources:
                form["strict_sources"] = dict(self._strict_sources)
        elif self._sources:
            if ref is None and self._manifest is not None:
                form["manifest"] = str((self._alias_manifest or self._manifest).path)
            if self._strict_sources:
                form["strict_sources"] = dict(self._strict_sources)
            if ref is None:
                form["sources"] = encode(self._sources, Mapping[str, AssetSourceValue])
            form.update(canonical=self._canonical, strict=self._strict, joint_map=self._joint_map, body_map=self._body_map)
            if ref is None:
                form["supplied"] = self._supplied
            if self._canonical_option is not None:
                form["canonical_option"] = self._canonical_option
            if self._mesh is not None:
                form["mesh"] = asdict(self._mesh)
            if self._repair is not None:
                form["repair"] = self._repair
            if self._explicit_backends is not None:
                form["known_backends"] = list(self._explicit_backends)
        else:
            form["ir"] = self._canonical_ir.to_dict()
        return form

    @classmethod
    def from_dict(cls, data: dict, *, replaying=True) -> "Asset":
        overrides = AssetOverrides.from_dict(data["overrides"]) if "overrides" in data else None
        if "composition" in data:
            return cls._replay_composition(data, overrides, replaying=replaying)
        if "ir" in data:
            return cls(AssetIR.from_dict(data["ir"]), overrides=overrides)
        canonical = data.get("canonical", "*")
        if "ref" in data:
            ref, package = data["ref"], data.get("package")
            if not isinstance(ref, str) or not (match := _ASSET_SCHEME.match(ref)):
                raise AssetError("Expected an asset ref with a URI scheme")
            if package is not None and not isinstance(package, Mapping):
                raise AssetError("Asset package must be an object")
            source = _resolve_ref(ref, match[1].lower(), package)
        else:
            from ..scene._codec import decode

            sources = decode(data["sources"], Mapping[str, AssetSourceValue])
            source = data.get("manifest") or (sources if data.get("supplied", True) else sources[canonical])
        return cls.load(source, canonical=canonical, canonical_option=data.get("canonical_option"),
                        strict=data.get("strict", True), strict_sources=data.get("strict_sources"), overrides=overrides,
                        body_map=data.get("body_map"), joint_map=data.get("joint_map"), name=data.get("name"),
                        known_backends=data.get("known_backends"), repair=data.get("repair"),
                        mesh=MeshImport(**data["mesh"]) if "mesh" in data else None)

    @classmethod
    def _replay_composition(cls, data, overrides, *, replaying):
        from .composition import _check_state_layout, _from_document

        recorded = data["composition"]
        recipe = _from_document(recorded, replaying=replaying)
        manifest = None
        asset = cls.compose(replace(recipe, sources={}), name=data["name"], overrides=overrides)
        if "ref" not in data:
            sources, discarded = asset._restore_composed_sources(recipe.sources)
            asset._composition = replace(recipe, sources=sources)
            if discarded:
                warnings.warn(f"Composition {asset.name!r}: {'; '.join(discarded)}; rebuilding the recorded recipe "
                              "(unavailable supplied realizations fall back to verbatim or generated parts)",
                              UserWarning, stacklevel=3)
        else:
            ref, package = data["ref"], data.get("package")
            if not isinstance(ref, str) or not (match := _ASSET_SCHEME.match(ref)):
                raise AssetError("Expected an asset ref with a URI scheme")
            if not isinstance(package, Mapping) or package.get("ref") != ref:
                raise AssetError("Expected recorded package provenance matching the assembled asset ref")
            source = current_manifest = None
            differences = []
            # Only the recorded parts are necessary for the graft. Inspection of
            # the assembled package and loading its optional realizations can fail independently.
            try:
                source = _resolve_ref(ref, match[1].lower(), package)
                current = cls.load(source)
                current_manifest = current.manifest
                resolved = current.to_dict()
            except AssetIntegrityError as exc:
                source = current_manifest = None  # do not use any supplied files from this package
                differences.append(f"current package failed verification ({exc})")
            except PermissionError as exc:
                source = current_manifest = None  # no permission to use the optional package
                differences.append(f"current package access denied ({exc})")
            except (AssetError, KeyError, OSError, TypeError, ValueError) as exc:
                differences.append(f"current package could not be inspected ({exc})")
            else:
                if resolved.get("composition") != recorded:
                    differences.append("recipe")
                current = resolved.get("package", {})
                if current.get("tier") != package.get("tier"):
                    differences.append(f"tier (recorded {package.get('tier')!r}, resolved {current.get('tier')!r})")
                if {k: v for k, v in current.items() if k != "tier"} != {k: v for k, v in package.items() if k != "tier"}:
                    differences.append("package provenance")
            if source is not None:
                root = source.manifest_path.resolve().parent
                sources, discarded = asset._restore_composed_sources(recipe.sources, root)
                differences.extend(discarded)
                asset._composition = replace(recipe, sources=sources)
                manifest = current_manifest or AssetManifest(source.manifest_path, "*", {}, {}, {}, {})
                manifest = replace(manifest, package=MappingProxyType(dict(package)), sources=MappingProxyType(sources))
            else:
                # Keep the recorded document even without a locally resolved manifest.
                asset._recorded_package = dict(package)
            if differences:
                warnings.warn(f"Resolved assembled package {ref!r} differs from the recording: "
                              f"{'; '.join(differences)}; rebuilding the recorded recipe (unavailable supplied "
                              "realizations fall back to verbatim or generated parts)", UserWarning, stacklevel=3)
        asset._recorded_sources = recipe.sources
        _check_state_layout(data.get("composition_layout"), asset.ir, asset.name)
        asset._manifest = manifest
        asset._strict_sources = dict(data.get("strict_sources", {}))
        asset._replaying_composition = replaying
        return asset

    def _restore_composed_sources(self, recorded, root=None):
        sources, discarded = {}, []

        def read(value):
            path = Path(value)
            file = (path.expanduser() if root is None else root / path).resolve()
            if root is not None and (path.is_absolute() or ".." in path.parts or not file.is_relative_to(root)):
                raise ValueError("not a package-relative file")
            if file not in self._alternative_imports:
                self._alternative_imports[file] = _read(file, cached=True)
            return file

        for key, value in recorded.items():
            try:
                if isinstance(value, Alternatives):
                    options = []
                    for option in value.options:
                        try:
                            options.append(replace(option, value=read(option.value)))
                        except (AssetError, KeyError, OSError, TypeError, ValueError) as exc:
                            discarded.append(f"unreadable composed source {key!r}/{option.label()} ({exc})")
                    if options:
                        refs = {ref for option in options for ref in (option.name, option.priority)}
                        sources[key] = replace(value, options=tuple(options),
                                               overrides={k: v for k, v in value.overrides.items() if v in refs})
                else:
                    file = read(value)
                    self._imports[key] = self._alternative_imports[file]
                    sources[key] = file
            except (AssetError, KeyError, OSError, TypeError, ValueError) as exc:
                discarded.append(f"unreadable composed source {key!r} ({exc})")
        self._sources, self._supplied = sources, bool(sources)
        return sources, discarded

    @property
    def consistency(self):
        """Canonical consistency results for each checked explicit source key."""
        return MappingProxyType(self._reports)

    @property
    def sources(self) -> Mapping[str, Union[Path, Alternatives[Path]]]:
        return MappingProxyType(self._sources)

    @property
    def has_alternatives(self) -> bool:
        return any(isinstance(value, Alternatives) for value in self._sources.values())

    @property
    def needs_variant_resolution(self) -> bool:
        from .materials import needs_resolution, replacements

        return (self.has_alternatives or any("." in key for key in self._sources) or any(replacements(self.overrides))
                or any(needs_resolution(geom.material) for link in self.ir.links for geom in link.visuals)
                or (self.composition is not None and any(part.needs_variant_resolution for part in self.composition.parts.values())))

    def _permits_collision_variant(self, key, role):
        return (role == "physics" and self.composition is None and key not in (None, "*", self._canonical)
                and "." not in key and not key.endswith(":render") and self._strict_sources.get(key) is False)

    def _ranked_consistency(self, source, path, key, role, *, native=False, usd_transport=False):
        checked = (path, key, role, native, usd_transport)
        if checked not in self._alternative_checks:
            from ._rename import rename_ir

            canonical = self._imports[self._canonical].ir
            joints, bodies = self._joint_map.get(key, {}), self._body_map.get(key, {})
            actual, joints = comparison_source(canonical, source.ir, joints, bodies, render_only=role == "render")
            collision_only = self._permits_collision_variant(key, role)
            evidence, differences = None, ()
            if collision_only:
                # Names and packed state semantics still need to be usable. For a
                # native found variant, other portable differences are evidence,
                # not values to replace in the backend-ready representation.
                from ..state.layout import asset_layout

                renamed = rename_ir(actual, joints, bodies)
                same_state = (canonical.root == renamed.root
                              and tuple(link.name for link in canonical.links) == tuple(link.name for link in renamed.links)
                              and asset_layout(canonical) == asset_layout(renamed))
                if not same_state:
                    problems = ("body, joint or actuator state layout differs",)
                else:
                    problems, evidence, contact = collision_variant(canonical, renamed, native=native)
                    if not problems and native:
                        # Readback uses the actual compiled source, without
                        # authored scene overrides or canonical substitutions.
                        problems, native_fields = native_differences(canonical, renamed, body_map=bodies)
                        differences = (*contact, *native_fields)
            elif native and usd_transport:
                realized = _transported_part_ir(canonical, rename_ir(actual, joints, bodies))
                problems = compare_cached(canonical, realized)
                if not problems:
                    problems = tuple(detail for feature, _, detail in compare_features(
                        canonical, realized, {}, {}, physics=True, render=False)
                        if feature not in {"collision", "collision_filter", "actuator_limits", "actuator_transmission"})
                    from .composition import eligible_pairs

                    if eligible_pairs(canonical) != eligible_pairs(realized):
                        problems += ("native USD collision eligibility differs",)
            else:
                problems = (compare_cached(canonical, actual, joints, bodies, physics=role != "render")
                            if actual is not canonical or joints or bodies else ())
                if not problems and role != "render" and actual is not canonical:
                    problems = tuple(detail for _, _, detail in compare_features(
                        canonical, actual, joints, bodies, physics=True, render=False))
                    problems += tuple(dynamics_differences(canonical, rename_ir(actual, joints, bodies)))
            self._alternative_checks[checked] = ConsistencyReport(key, not problems, problems, evidence,
                                                                  tuple(dict.fromkeys(differences)))
        return self._alternative_checks[checked]

    def handle(self, backend: str, role: Optional[Role], *, variant: Optional[str] = None,
               visual_quality: Quality = "lossless", collision_quality: Quality = "lossless",
               static: bool = False) -> "AssetHandle":
        """Resolve backend/variant, role, family and wildcard keys before ranking options."""
        if role not in (None, "physics", "render") or (variant is not None and role != "render"):
            raise ValueError(f"invalid asset consumer role/variant: {role!r}/{variant!r}")
        keys = consumer_keys(backend, role, (f for f, members in self._families.items() if backend in members), variant)
        selected = next((k for k in keys if k in self._sources and
                         not (role == "render" and self._permits_collision_variant(k, "physics"))), None) if self._supplied else None
        return AssetHandle(self, backend, role, selected, keys, variant=variant,
                           **quality_kwargs(visual_quality, collision_quality, static=static))


class AssetHandle:
    """Backend/role-specific lookup; ranked options are evaluated only for a requested consumer."""

    def __init__(self, asset, backend, role, key, keys=(), *, variant=None,
                 visual_quality="lossless", collision_quality="lossless", static=False):
        simplifier(visual_quality, collision_quality)
        self.export_quality = quality_kwargs(visual_quality, collision_quality, static=static)
        self._quality_probes = {}
        self._asset, self._backend, self._role, self._key = asset, backend, role, key
        self._keys = keys
        self._variant = variant
        self._composition_part = False
        self._part_source_pinned = False
        self._results = {}
        self._reports = {}
        if asset.composition is not None:
            self._composition_report = None
        self._used_native = None
        self._choice = None
        self._selected_ir = None
        self._target_versions = None
        self._material_resolver = None
        self._material_forces_conversion = False
        self._resolve_authored_materials = False
        self._preserve_native_material_formats = frozenset()
        self._consumer = keys[0] if keys else backend
        if role == "render" and variant is not None:
            from .materials import MaterialResolver, replacements

            spec = asset._backends.get(backend)
            if spec and spec.render:
                self._material_forces_conversion = any(replacements(asset.overrides))
                caps = spec.render.capabilities
                caps = caps.for_variant(variant)
                if caps.material_channels or self._material_forces_conversion:
                    self._material_resolver = MaterialResolver(keys[0], keys, caps.material_channels,
                        classic=caps.classic_material, classic_reflectance=caps.classic_reflectance,
                        classic_pbr_factors=caps.classic_pbr_factors, base_color_emission=caps.base_color_emission, linear_baked_base_color=caps.linear_baked_base_color,
                        alpha_test=caps.material_alpha_test,
                        authored=True)
                    self._resolve_authored_materials = caps.resolve_authored_materials
                    self._preserve_native_material_formats = caps.preserve_native_material_formats

    @property
    def needs_variant_resolution(self):
        return self._asset.needs_variant_resolution or self._material_resolver is not None

    def material_decisions(self):
        """Typed decisions from the selected renderer materials."""
        if self._material_resolver is not None:
            for selection, _ in self._material_resolver.selections.values():
                yield from selection.fallbacks

    @property
    def material_report(self):
        return self._material_resolver.report if self._material_resolver else {}

    @property
    def ranked(self):
        return isinstance(self._asset._sources.get(self._key), Alternatives)

    @property
    def provenance(self) -> Optional[AssetSelection]:
        """Most recent eligible asset choice. See ``selections`` for the per-target history."""
        return self._choice

    def _render_representation(self, source, path, *, native=False):
        if self._material_resolver is not None:
            self._material_resolver.selections.clear()
        selected, _ = self._converted_ir(source, path, native=native)
        links = {link.name: link for link in selected.links}
        canonical = self.composition.ir if self.composition is not None else self._asset.ir
        # Keep link/frame order canonical but resolve visual resources relative
        # to the selected source (or its bundle), not the canonical file.
        return replace_ir(selected, links=tuple(replace(link, visuals=links.get(link.name, link).visuals)
                                                for link in canonical.links),
                          joints=canonical.joints, frames=canonical.frames, root=canonical.root)

    def _refusal(self, code, detail, path=None):
        return ASSET_RULES.decide(f"asset.{code}", "source", subject=str(path) if path is not None else self.ir.name,
                                  detail=detail, role=self.role, consumer=self._consumer)

    def needs_physics_preflight(self):
        spec = self._asset._backends.get(self._backend)
        source = self._asset._imports.get(self._key or self._asset._canonical)
        return bool(self.role == "physics" and spec and "mujoco" in spec.families and source is not None
                    and "mocap" in source.loss.features())

    def _decisions(self, source, result, native, target, *, proxy=False):
        spec = self._asset._backends.get(self._backend)
        native_features = frozenset()
        portable_import = not self._verbatim(native, target)
        if spec and spec.render and native and self.role == "render":
            native_features |= spec.render.native_asset_features
        accepted = ("asset.diagnostic.inertia_repaired",) if self._asset._repair == "inertia" else ()
        args = dict(consumer=self._consumer, accepted=accepted, ranked=self.ranked)
        items = []
        if self.role == "physics" and spec and "mujoco" in spec.families and source is not None:
            for entry in source.loss.entries:
                if entry.feature == "mocap":
                    items.append(ASSET_RULES.decide("asset.mocap.unsupported", entry.item, subject=entry.item,
                        detail="Embedded mocap bodies must remain direct children of the native world",
                        role=self.role, consumer=self._consumer))
        if source is not None and portable_import:
            items.extend(loss_fallbacks(source.loss, self.role, native_features=native_features, **args))
        if result is not None and not native:
            restored = transport_rules(self._backend, self.role, target, self._asset.ir)
            items.extend(loss_fallbacks(result.loss, self.role, proxy=proxy, restored=restored, **args))
        if source is not None and portable_import:
            items.extend(diagnostic_fallbacks(source.diagnostics, self.role, **args))
        if result is not None:
            items.extend(diagnostic_fallbacks(result.diagnostics, self.role, **args))
        if self.role == "physics" and (composition := self.composition) is not None:
            items.append(ASSET_RULES.decide(f"asset.composition.{composition.realization}", self._asset.name,
                                          detail=composition.reason, role=self.role, consumer=self._consumer))
        if self.role == "physics" and (self._composition_part or self.composition is not None) and self._verbatim(native, target):
            sources = [(None, source.loss)] if source is not None else (
                [(name, part.input_loss) for name, part in self.composition.leaves()] if self.composition is not None else ())
            for name, losses in sources:
                pairs = LossReport(tuple(replace(x, item=f"{name}/{x.item}") if name else x
                                         for x in losses.entries if x.feature == "explicit_contact_pair"))
                items.extend(loss_fallbacks(pairs, self.role, native_features={"explicit_contact_pair"}, **args))
        diagnostics = self._asset.diagnostics if portable_import else self._asset._patched[1]
        items.extend(diagnostic_fallbacks(diagnostics, self.role, **args))
        return tuple(dict.fromkeys(items))

    def _native_usd_ir(self, source):
        from ._rename import rename_ir

        canonical = self._asset.ir
        bodies = self._asset._body_map.get(self._key, {})
        actual, joints = comparison_source(canonical, source.ir, self._asset._joint_map.get(self._key, {}), bodies)
        actual = apply_overrides(rename_ir(actual, joints, bodies), self.overrides)[0]
        return _transported_part_ir(canonical, actual)

    def _transports_usd(self, path):
        return (self.role == "physics" and path is not None and _format(path) == "usd"
                and attaches_converted_parts(self._backend, self.role, "usd"))

    def _check_source(self, source, path, *, native=False):
        if source is not None and self.composition is not None:
            if any(verbatim_composition(self._backend, self.role, target) for target in self._targets()):
                return None  # The adapter checks its actual realization after patches/export.
            if self._composition_report is None:
                from .composition import certify_realization

                realized = apply_overrides(source.ir, self.overrides)[0]
                self.record_composition_check(certify_realization(self.composition, realized, str(path)))
            return self._composition_report
        return (self._asset._ranked_consistency(source, path, self._key, self.role, native=native,
                                                usd_transport=native and self._transports_usd(path))
                if source is not None and self._key is not None and self.role is not None else None)

    def _variant_decisions(self, check):
        if check is None:
            return ()
        geometry = "asset.collision_variant"
        dynamics = "asset.native_variant_difference"
        return (*[ASSET_RULES.decide(geometry, name, detail=f"source key {self._key!r} explicitly allows collision geometry changes",
                                     consumer=self._consumer, role=self.role, accepted=(geometry,))
                  for name in check.collision_variant or ()],
                *[ASSET_RULES.decide(dynamics, detail, detail=detail, consumer=self._consumer, role=self.role, accepted=(dynamics,))
                  for detail in check.native_differences])

    def _record_explicit(self, target, path, result, source, native, *, proxy=False):
        path = path or self._asset._canonical_path
        reason = (f"explicit source key {self._key!r}" if self._key else
                  "verbatim composition" if native and source is None and self.composition is not None else
                  "canonical source")
        check = self._check_source(source, path, native=native)
        if check is not None and not check.ok and self.composition is None:
            items = tuple(self._refusal("canonical_mismatch", detail, path) for detail in check.problems)
        else:
            items = (*self._decisions(source, result, native, target, proxy=proxy), *self._variant_decisions(check))
        if self.role is not None and (refused := tuple(item for item in items if item.category == "refused")):
            label = f"{self._consumer}: asset {self._asset.name!r} ({reason}) cannot be used"
            raise SelectionError(label + ": " + "; ".join(map(str, refused)), items=refused)
        if proxy:
            return
        selection = Selection(self._consumer, 0, Alternative(0, path), items, reason, ((0, items),))
        resolved_path = result.path if result is not None else path
        self._reports[target or "ir"] = self._choice = AssetSelection(self._key or self._asset._canonical, self.role,
            target, selection, self._asset._canonical_ir.provenance, source.ir.provenance if source else None, resolved_path, native,
            collision_variant=check.collision_variant if check is not None else None)
        if self.role == "render" and (source is not None or self._material_resolver is not None):
            self._selected_ir = self._render_representation(source, path, native=native)
        elif self._asset._permits_collision_variant(self._key, self.role):
            self._selected_ir = self._converted_ir(source, path, native=native, collision_variant=True)[0]
        elif source is not None and native and self.composition is None and self._transports_usd(path):
            self._selected_ir = self._native_usd_ir(source)

    def _collision_representation(self, selected):
        canonical = self._asset._canonical_ir
        by_name = {link.name: link for link in selected.links}

        def colliders(before, after):
            for i, geom in enumerate(after):
                source = before[i] if len(before) == len(after) else before[0]
                mesh = geom.geometry
                if isinstance(mesh, Mesh):
                    mesh = replace(mesh, path=str(resolve(selected, mesh.path)))
                yield replace(geom, geometry=mesh, contact=source.contact)

        # A decomposition can name its pieces in the selected collision filter.
        links = tuple(replace(link, collisions=tuple(colliders(link.collisions, by_name[link.name].collisions)))
                      for link in canonical.links)
        return replace_ir(canonical, links=links, collision_filter=selected.collision_filter)

    @property
    def selections(self) -> Mapping[str, AssetSelection]:
        return MappingProxyType(self._reports)

    def unpatched_part_ir(self) -> AssetIR:
        """Native part IR before this handle's portable overrides are applied."""
        if self.source_path is None or self.source_path == self._asset._canonical_path:
            return self._asset._canonical_ir
        source = self._asset._alternative_imports[self.source_path]
        return self._converted_ir(source, self.source_path, native=True, apply_patches=False)[0]

    @property
    def input_path(self) -> Path | None:
        """The selected original source, before conversion, if backed by a file."""
        return self.source_path or self._asset._canonical_path

    @property
    def input_loss(self) -> LossReport:
        """Portable import losses on the selected original source."""
        path = self.input_path
        source = (self._asset._alternative_imports.get(path) if path is not None else
                  self._asset._imports.get(self._asset._canonical))
        return source.loss if source is not None else LossReport()

    def record_composition_check(self, report: ConsistencyReport) -> None:
        """Keep the adapter's build-time native check on this selected handle."""
        self._composition_report = report

    def composition_document(self) -> dict:
        """Serialize this composite using the same recipe and asset refs as recordings."""
        return self._asset.to_dict()

    @property
    def composition(self) -> CompositionHandle | None:
        return self._composition_handle

    @cached_property
    def _composition_handle(self):
        recipe = self._asset.composition
        if recipe is None:
            return None
        from .composition import CompositionHandle, CompositionMismatch, graft, require_part_constraints

        attaches_converted = any(attaches_converted_parts(self._backend, self.role, target) for target in self._targets())
        parts = {name: asset.handle(self._backend, self.role, variant=self._variant) for name, asset in recipe.parts.items()}
        for part in parts.values():
            part._composition_part = self.role == "physics" and verbatim_composition(self._backend, self.role, "mjcf")
            if not attaches_converted:
                part.prepare()
            elif part.ranked:
                part._prepare_composition_source()
        selected = {name: part.selected_part_ir() for name, part in parts.items()}
        if self.role == "physics":
            for name, part in parts.items():
                if part._asset._permits_collision_variant(part._key, self.role):
                    try:
                        require_part_constraints(recipe.parts[name].ir, selected[name], self._consumer, name)
                    except CompositionMismatch as error:
                        if not self._asset._replaying_composition:
                            raise
                        warnings.warn(f"{error}; replay physics differs from the recording", UserWarning, stacklevel=3)
        ir, names = graft(recipe, selected)
        def group_override(overrides):
            filt = overrides.collision_filter
            return ((filt is not None and (filt.groups or filt.group_exclusions)) or
                    any(geom.groups is not None for geom in (*overrides.geoms.values(), *overrides.collision_geoms.values())))

        def non_verbatim(name, part):
            if attaches_converted:
                # The adapter can reference a per-part export as well as native input.
                return None
            if part.composition is not None and part.composition.realization == "verbatim":
                return None
            if not part.native or not verbatim_composition(self._backend, self.role, part.selected_target):
                return f"part {name!r} has no role-selected native source"
            if any(a != b for aliases in (part.body_map, part.joint_map) for a, b in aliases.items()):
                return f"part {name!r} uses native aliases"
            if group_override(part.overrides):
                return f"part {name!r} changes collider groups"
            return None

        if self._key is not None:
            realization, reason = "supplied", f"selected composed source {self._key!r}"
        elif self._asset.ir.frozen_joints:
            realization, reason = "generated", "composition overrides freeze joints"
        elif not attaches_converted and group_override(self.overrides):
            realization, reason = "generated", "composition overrides change the shared collider groups"
        elif (reason := next((why for name, part in parts.items() if (why := non_verbatim(name, part))), None)) is not None:
            realization = "generated"
        else:
            realization, reason = "verbatim", ("reference each selected part USD in an anonymous stage" if attaches_converted else
                                               "all parts can be attached from their selected native sources")
        raw = replace_ir(ir, name=self._asset.name)
        ir, _ = apply_overrides(raw, self.overrides)
        if realization == "verbatim" and self.export_quality and any(
                self._needs_quality_export(ir, target) for target in self._targets()):
            realization, reason = "generated", "export quality reduces the portable composition"
        composition = CompositionHandle(MappingProxyType(parts), MappingProxyType(names), ir, realization,
                                        self._asset._strict_sources.get(self._key, recipe.strict), self._asset._replaying_composition,
                                        raw, reason)
        if realization == "generated" and self.role == "physics" and verbatim_composition(self._backend, self.role, "mjcf"):
            composition.require_exact_imports(self._consumer)
        return composition

    def generate_composition(self, reason):
        """Use the complete portable graft when the native attachment path does not apply."""
        composition = self.composition
        composition.require_exact_imports(self._consumer)
        self._composition_handle = replace(composition, realization="generated", reason=reason)
        self._reports.clear()
        self.prepare()

    def selected_part_ir(self):
        """The role-selected part IR, including overrides and native aliases."""
        if self.composition is not None or self._selected_ir is not None or self._key is None:
            return self.ir
        path = self.source_path
        source = self._asset._alternative_imports.get(path)
        if source is None:
            return self.ir
        variant = self._asset._permits_collision_variant(self._key, self.role)
        if self._transports_usd(path) and self._is_native(path, "usd", False) and self._asset._repair is None:
            return self._converted_ir(source, path, native=True)[0] if variant else self._native_usd_ir(source)
        return self._converted_ir(source, path, collision_variant=variant)[0]

    def physics_ir_for(self, backend: str) -> AssetIR:
        """Resolve another physics consumer without changing this handle's selection."""
        if self.role == "physics" and backend == self._backend:
            return self.ir
        handle = self._asset.handle(backend, "physics", **self.export_quality)
        # Compositions resolve their own part handles lazily in .ir. Explicit
        # source variants need selection first, but not a live simulator.
        if self._asset.composition is None:
            handle.prepare()
        return handle.ir

    @property
    def canonical_source_path(self) -> Optional[Path]:
        """The original canonical file, not a derivative or a backend variant."""
        return self._asset._canonical_path

    @property
    def canonical_ir(self) -> AssetIR:
        """The authored, patched IR before selecting a backend representation."""
        return self._asset.ir

    @property
    def ir(self) -> AssetIR:
        # Layout is canonical; values are from the selected role representation
        # when it has one (visual geometry or a physics collision variant).
        if self._selected_ir is not None:
            return self._selected_ir
        handle = self.composition
        return handle.ir if handle is not None else self._asset.ir

    @property
    def role(self) -> Optional[Role]:
        return self._role

    @property
    def overrides(self) -> AssetOverrides:
        """Build/runtime patches for backend code consuming a verbatim supplied file."""
        return self._asset.overrides

    @property
    def source_key(self) -> Optional[str]:
        return self._key

    @property
    def source_path(self) -> Optional[Path]:
        """Selected supplied file, if any; ``file(target)`` may instead return a conversion."""
        source = self._asset.sources.get(self._key)
        if isinstance(source, Alternatives):
            if self._choice and self._part_source_pinned:
                return self._choice.selection.value.resolve()
            return self._choice.resolved_path if self._choice else None
        if self._choice and self._choice.native:
            return self._choice.resolved_path
        return source

    def canonical_rebased_usd(self):
        """Exact read-only source of this render choice, if portability was required by a free-base rebase.

        This is not a native physics alternative. A renderer must verify and compose just the
        visual payload in the canonical link frame; ``file("usd")`` is unchanged.
        """
        if (self.role != "render" or self.composition is not None or self.ranked
                or self.overrides != AssetOverrides() or self._material_forces_conversion):
            return None
        manifest = self._asset.manifest
        path = self.source_path
        if (manifest is None or not manifest.hashes or path is None or path != self._asset._canonical_path
                or path.suffix.lower() not in (".usd", ".usda", ".usdc")
                or len(manifest.sources) != 1 or len(self.ir.links) != 1 or self.ir.joints):
            return None
        prior = self._asset._alternative_imports.get(path)
        if prior is None or not any(item.code == "USD_FREE_BASE_REBASED" for item in prior.diagnostics):
            return None
        return path, manifest, prior.ir

    @property
    def joint_map(self) -> Mapping[str, str]:
        return MappingProxyType(self._asset._joint_map.get(self._key, {}) if self._used_native is not False else {})

    @property
    def body_map(self) -> Mapping[str, str]:
        return MappingProxyType(self._asset._body_map.get(self._key, {}) if self._used_native is not False else {})

    def _targets(self):
        spec = self._asset._backends.get(self._backend)
        roles = ((getattr(spec, self._role, None),) if self._role else
                 (getattr(spec, "physics", None), getattr(spec, "render", None)))
        return tuple(dict.fromkeys(_FORMATS.get(t, t) for r in roles if r for t in r.asset_targets))

    def _verbatim(self, native, target):
        return native and verbatim_asset(self._backend, self.role, target)

    def _needs_quality_export(self, ir, target):
        if not self.export_quality:
            return False
        from ._export_quality import QualityPlan

        # Imported alternative files have no recipe policy of their own. Use
        # the scoped graft for the native-vs-generated decision when supplied.
        if not hasattr(ir, '_quality_parts') and hasattr(self._asset.ir, '_quality_parts'):
            ir = self._asset.ir
        key = (id(ir), target)
        if key not in self._quality_probes:
            self._quality_probes[key] = QualityPlan(ir, self.role, target, **self.export_quality).changed
        return self._quality_probes[key]

    def _is_native(self, path, target, proxy):
        if self._asset.ir.frozen_joints:
            return False  # The original native file still contains the movable joints.
        accepted = self._targets()
        convert = self._material_forces_conversion or (
            self._resolve_authored_materials and target not in self._preserve_native_material_formats)
        manifest = self._asset.manifest
        if self.role != 'render' and self._asset.physics_provenance:
            convert = True
        if target == 'urdf+glb' and manifest is not None and manifest.urdf_mesh_axes == 'urdf':
            convert = True  # Native URDF loaders do not see the package's import option.
        source = self._asset._alternative_imports.get(path)
        if self.role != "render" and target in ('urdf+glb', 'mjcf') and source is not None:
            # An underspecified native description would bypass the shared
            # approximation. Leave supplied USD verbatim by policy.
            convert |= (any(l.fixed_massless for l in source.ir.links)
                        or any(e.feature in ('derived_inertia', 'inertia_inferred') and e.action == 'approximated'
                               for e in source.loss.entries))
        if self.role == "physics" and disables_colliders(self.overrides):
            # MJCF and Isaac USD can edit native masks on a working scene.
            # Other transports must materialize the edited IR.
            convert |= not ((target == "mjcf" and self._verbatim(True, target)) or
                            (target == "usd" and self._transports_usd(path)))
        if target == "usd" and (source := self._asset._alternative_imports.get(path)) is not None:
            # Native actor and render bindings read body-frame poses. A source
            # with a rebased free body must transport the stage frame instead.
            convert |= any(d.code == "USD_FREE_BASE_REBASED" for d in source.diagnostics)
        return bool(not convert and target and not proxy and target == _format(path)
                    and (not accepted or target in accepted))

    def _converted_ir(self, source, path, *, native=False, collision_variant=False, apply_patches=True):
        resolver = None if native else self._material_resolver
        if path == self._asset._canonical_path or source is None:
            if (composition := self.composition) is not None:
                return ((composition.ir, ()) if resolver is None else
                        apply_overrides(composition.ir, AssetOverrides(), material_resolver=resolver))
            if resolver is None:
                return self._asset.ir, ()
            base = self._asset._canonical_ir
            ir, diagnostics = apply_overrides(base, self.overrides, material_resolver=resolver)
            if hasattr(base, "_bundle_paths"):
                bind(ir, base._bundle_paths)
            return ir, diagnostics
        from ._rename import rename_ir

        actual = source.ir
        joints, bodies = self._asset._joint_map.get(self._key, {}), self._asset._body_map.get(self._key, {})
        if (self.ranked or collision_variant) and self._asset.composition is None:
            actual, joints = comparison_source(self._asset._imports[self._asset._canonical].ir, actual, joints, bodies,
                                               render_only=self.role == "render")
        ir = rename_ir(actual, joints, bodies)
        if self.role != 'render' and self._asset.manifest and self._asset.manifest.physics:
            ir, _ = _package_physics(ir, self._asset.manifest.physics, source, self._asset._mesh)
        ir = replace_ir(ir, controllers=self._asset._canonical_ir.controllers)
        if collision_variant and not native:
            ir = self._collision_representation(ir)
        repairs = ()
        if self.ranked and self._asset._repair == "inertia":
            from .repair import repair_inertia

            ir, repairs = repair_inertia(ir)
        ir = replace_ir(ir, name=self._asset.name)
        if not apply_patches:
            return ir, repairs
        ir, diagnostics = apply_overrides(ir, self.overrides, material_resolver=resolver)
        return ir, (*repairs, *diagnostics)

    def _prepare_composition_source(self):
        # Rank the imported inputs without requiring an intermediate artifact.
        # The chosen part is materialized only if the adapter needs it.
        _, _, _, self._selected_ir, _ = self._select(self._targets()[0], False, source_only=True)
        self._part_source_pinned = True

    def _select(self, target, proxy, *, source_only=False):
        values = self._asset._sources[self._key]
        evaluated = {}
        consumer = self._keys[0] if self._keys else self._backend
        resolver = self._material_resolver

        def evaluate(value):
            path = value
            previous = resolver.selections.copy() if resolver is not None else None
            if resolver is not None:
                resolver.selections.clear()
            try:
                path = value.resolve()
                source = self._asset._alternative_imports.get(path)
                if source is None:
                    source = self._asset._alternative_imports[path] = _read(
                        path, cached=True, mesh=self._asset._mesh, manifest=self._asset.manifest)
                native = (self._is_native(path, target, proxy) and self._asset._repair is None
                          and not _missing_native_texture(source)
                          and not self._needs_quality_export(source.ir, target))
                report = self._check_source(source, path, native=native)
                if report is not None and not report.ok and self.composition is None:
                    return tuple(self._refusal("canonical_mismatch", detail, path) for detail in report.problems)
                # Native consumers may consume features the portable reader
                # cannot decode. Without a declared native capability this is
                # still a real fallback; MDL is not inferred from a USD suffix.
                if source_only:
                    evaluated[value] = ExportResult(path, (path,)), source, path, native, report.collision_variant if report else None
                    return self._variant_decisions(report)
                if native or target is None:
                    result = ExportResult(path, (path,))
                    if not native and resolver is not None:
                        _, diagnostics = self._converted_ir(source, path)
                        result = replace(result, diagnostics=diagnostics)
                else:
                    exporter = get_exporter(target)
                    ir, diagnostics = self._converted_ir(source, path, collision_variant=self._asset._permits_collision_variant(self._key, self.role))
                    result = export_cache.export_cached(ir, exporter, self.role, proxy, backend=self._backend,
                                                  target_versions=self._target_versions, **self.export_quality)
                    result = replace(result, diagnostics=(*diagnostics, *result.diagnostics))
                items = (*self._decisions(source, result, native, target, proxy=proxy), *self._variant_decisions(report))
                if resolver is not None:
                    items += tuple(self.material_decisions())
                evaluated[value] = ((result if self._verbatim(native, target) else _merge_source(result, source)),
                                    source, path, native, report.collision_variant if report is not None else None)
                return items
            except SelectionError as exc:
                return exc.items or (self._refusal("source_unavailable", str(exc), path),)
            except (AssetError, OSError) as exc:
                from .composition import CompositionMismatch

                if isinstance(exc, CompositionMismatch):
                    raise
                detail = "\n".join(map(str, exc.diagnostics)) if isinstance(exc, AssetError) and exc.diagnostics else str(exc)
                return (self._refusal("source_unavailable", detail, path),)
            finally:
                if resolver is not None:
                    resolver.selections.clear()
                    resolver.selections.update(previous)

        selection = self._choice.selection if self._part_source_pinned and not source_only and not proxy else None
        if selection is None:
            selection = choose(values, evaluate, consumer=consumer, override_keys=self._keys)
        else:
            items = tuple(evaluate(selection.value))
            if refused := tuple(item for item in items if item.category == "refused"):
                raise SelectionError(f"{consumer}: {selection.value}: " + "; ".join(map(str, refused)), items=refused)
            selection = replace(selection, fallbacks=items, considered=((selection.index, items),))
        result, source, path, native, collision_evidence = evaluated[selection.value]
        reviewed = tuple({"option": values.options[i].name if values.options[i].name is not None else values.options[i].priority,
                          "path": str(values.options[i].value),
                          "fallback_items": [item.to_metadata() for item in items if item.is_fallback]}
                         for i, items in selection.considered)
        report = AssetSelection(self._key, self.role, target, selection, self._asset._canonical_ir.provenance,
                                source.ir.provenance, path, native, reviewed, collision_evidence)
        if not proxy:
            self._reports[target or "ir"] = self._choice = report
        selected_ir = None
        if not proxy:
            if self.role == "render":
                selected_ir = self._render_representation(source, path, native=native)
            elif self._asset._permits_collision_variant(self._key, self.role):
                selected_ir = self._converted_ir(source, path, native=native, collision_variant=True)[0]
            elif native and self.composition is None and self._transports_usd(path):
                selected_ir = self._native_usd_ir(source)
        materials = self._material_resolver.selections.copy() if self._material_resolver is not None and not proxy else {}
        return result, native, report, selected_ir, materials

    def prepare(self):
        """Prepare the consumer's preferred target before simulator construction."""
        targets = self._targets()
        target = targets[0] if targets else None
        if self.ranked:
            self._result(target, False)
        elif self.composition is not None and self.composition.realization == "verbatim":
            # A native composition adapter attaches the parts directly; do
            # not pre-export a generated file that it won't consume.
            self._used_native = True
            self._record_explicit(target, None, None, None, True)
        elif target and self.ir.deformable_rest is None:
            path = self.source_path
            native = _format(path) if path is not None else None
            self._result(native if native in targets else target, False)
        else:
            source = self._asset._imports.get(self._key or self._asset._canonical)
            self._record_explicit(None, self.source_path, None, source, False)

    def for_target_versions(self, versions):
        """Use the host's simulator versions while keeping the same consumer policy."""
        if tuple(versions) != self._target_versions:
            self._target_versions = tuple(versions)
            self._results.clear()
        return self

    def cached_artifacts(self):
        """Yield (target, proxy, result) for exports already resolved by this handle."""
        for (target, proxy), entry in self._results.items():
            yield target, proxy, entry[0] if isinstance(entry, tuple) else entry

    @property
    def used_native(self):
        """Whether the resolved file was native, or None before target resolution."""
        return self._used_native

    def representation_key(self):
        """Build-time identity, independent of how the consumer justified the choice."""
        aliases = (tuple(sorted(self.joint_map.items())), tuple(sorted(self.body_map.items())))
        if self._choice is not None:
            report = self._choice
            material = self.ir.content_hash() if self._material_resolver is not None or self._asset.composition is not None else None
            return report.resolved_path, report.target, report.native, aliases, material
        return self._asset._sources.get(self._key, self._asset._canonical_path), None, None, aliases


    def _result(self, target, proxy):
        native = target.strip().lower().lstrip(".") if target is not None else None
        native = _FORMATS.get(native, native)
        if self.ranked:
            key = (native, proxy)
            if key not in self._results:
                self._results[key] = self._select(native, proxy)
            result, verbatim, report, selected_ir, materials = self._results[key]
            if not proxy:
                self._used_native, self._choice, self._selected_ir = verbatim, report, selected_ir
                if self._material_resolver is not None:
                    self._material_resolver.selections.clear()
                    self._material_resolver.selections.update(materials)
            return result
        supplied = self._asset._sources.get(self._key)
        source = self._asset._imports.get(self._key if supplied is not None else self._asset._canonical)
        path = supplied or self._asset._canonical_path
        if supplied is not None and source is None:
            item = self._refusal("source_unavailable", f"No usable IR for {self._key}", supplied)
            if self.role is not None:
                raise SelectionError(str(item), items=(item,))
            raise AssetError("Cannot convert an unchecked supplied asset", (Diagnostic(
                "error", "ASSET_SOURCE_UNCONVERTIBLE", item.detail, str(supplied)),))
        verbatim = verbatim_asset(self._backend, self.role, native)
        # A lone canonical file normally uses the overridden IR. Opt into a
        # verbatim load only when doing so would not skip authored patches.
        implicit_native = verbatim and (self._asset.ir is self._asset._canonical_ir or self._composition_part)
        use_native = ((supplied is not None or implicit_native) and path is not None
                      and self._is_native(path, native, proxy) and self._asset._repair is None)
        if (use_native and not (source and _missing_native_texture(source))
                and not self._needs_quality_export(source.ir if source else self._asset.ir, native)):
            result = ExportResult(path, (path,))
            self._record_explicit(native, path, result, source, True)
            self._used_native = True
            return result if verbatim else _merge_source(result, source)
        exporter = get_exporter(target)
        key = (exporter.target, proxy)
        if key not in self._results:
            variant = self._check_source(source, path) if self._asset._permits_collision_variant(self._key, self.role) else None
            if variant is not None and not variant.ok:
                self._record_explicit(exporter.target, path, None, source, False, proxy=proxy)
            ir, diagnostics = self._converted_ir(source, path, collision_variant=variant is not None)
            try:
                result = export_cache.export_cached(ir, exporter, self.role, proxy, backend=self._backend,
                                              target_versions=self._target_versions, **self.export_quality)
            except (AssetError, OSError) as exc:
                if self.role is None:
                    raise
                item = self._refusal("source_unavailable", str(exc), path)
                raise SelectionError(str(item), items=(item,)) from exc
            self._results[key] = replace(result, diagnostics=(*diagnostics, *result.diagnostics))
        result = self._results[key]
        self._record_explicit(exporter.target, path, result, source, False, proxy=proxy)
        if not proxy:
            self._used_native = False
        return _merge_source(result, source)

    def file(self, target: str) -> Path:
        """Use the matching supplied file verbatim, or lazily convert/export through the cache."""
        return self._result(target, False).path

    def proxy(self, target: str) -> Path:
        """Request a separate export with cheap untextured proxy visuals."""
        return self._result(target, True).path

    def loss(self, target: str) -> LossReport:
        return self._result(target, False).loss

    @property
    def has_selection(self) -> bool:
        return self.provenance is not None

    @property
    def selected_target(self) -> str | None:
        selected = self.provenance
        return selected.target if selected is not None else None

    @property
    def consistency_passed(self) -> bool:
        result = self.consistency
        return result is not None and result.ok

    @property
    def native(self) -> bool:
        """Whether a resolved target consumes the selected file verbatim."""
        return self._used_native is True

    @property
    def supplied(self) -> bool:
        """Whether resolution selected a supplied source (it may still need conversion)."""
        return self._key is not None

    @property
    def consistency(self) -> Optional[ConsistencyReport]:
        if self._asset.composition is not None:
            return self._composition_report
        if self._choice is not None:
            path = self._choice.selection.value
            native = self._choice.native
            checked = self._asset._alternative_checks.get((path, self._key, self.role, native,
                                                          native and self._transports_usd(path)))
            if checked is not None:
                return checked
            if self.ranked:
                return ConsistencyReport(self._key, True)
        return self._asset._reports.get(self._key)


class Assets(Mapping[str, AssetHandle]):
    """The handles for every entity of a scene, for one backend and one role (entity name -> handle)."""

    def __init__(self, handles: Mapping[str, AssetHandle], role: Role):
        self._handles = dict(handles)
        self.role = role

    def __getitem__(self, entity: str) -> AssetHandle:
        return self._handles[entity]

    def __iter__(self) -> Iterator[str]:
        return iter(self._handles)

    def __len__(self) -> int:
        return len(self._handles)
