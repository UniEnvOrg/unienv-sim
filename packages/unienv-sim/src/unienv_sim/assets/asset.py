"""Assets as users give them, and the lazy handles backends receive.

``Asset.load`` accepts one file, or a mapping from backend keys to hand-tuned files. One
source is canonical: the IR is built from it, and it defines canonical joint / body order,
the kinematics generic nodes and IK rely on, and the state space. Supplied per-backend files
are used verbatim after a consistency check against the canonical IR; everything else is
generated from the IR on first access, through a content-addressed cache.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import Iterator, Literal, Mapping, Optional, Sequence, Tuple, Union
import warnings

from . import _cache
from ._consistency import compare
from ._resources import bind, replace_ir
from .convert import (AssetError, Diagnostic, ExportResult, LossReport,
                      Role, get_exporter, get_importer)
from .ir import AssetIR
from .overrides import AssetOverrides, apply_overrides, merge_overrides

_BUILTIN_BACKENDS = ("mujoco", "mjx", "mjwarp", "genesis", "isaaclab", "blender")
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


def _format(path):
    suffix = path.suffix.lower()[1:]
    return _FORMATS.get(suffix, suffix)


def _read(path, *, cached=False):
    if _format(path) == "ir-json":
        from .exporters.ir_json import read

        return read(path)
    importer = get_importer(path.suffix.lower().lstrip("."))
    if cached and _format(path) == "mjcf":
        from .importers.mjcf import MJCFImporter

        if type(importer) is MJCFImporter:
            from ._import_cache import load_mjcf

            return load_mjcf(importer, path)
    return importer.load(path)


@dataclass(frozen=True)
class ConsistencyReport:
    """Result of checking a supplied per-backend file against the canonical IR (names, tree structure,
    forward kinematics at random configurations, joint limits, and inertia for physics files)."""
    key: str
    ok: bool
    problems: Tuple[str, ...] = ()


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
        self._strict = True
        self._body_map = {}
        self._joint_map = {}
        self._reports = {}
        self._imports = {}
        self._diagnostics = ()
        self._repair = None
        self._known, self._families, self._backends = discovery
        self._explicit_backends = None

    @classmethod
    def load(
        cls,
        source: Union[str, Path, Mapping[str, Union[str, Path]]],
        *,
        canonical: str = "*",
        strict: bool = True,
        joint_map: Optional[Mapping[str, Mapping[str, str]]] = None,
        body_map: Optional[Mapping[str, Mapping[str, str]]] = None,
        overrides: Optional[AssetOverrides] = None,
        name: Optional[str] = None,
        known_backends: Optional[Sequence[str]] = None,
        repair: Optional[Literal["inertia"]] = None,
    ) -> "Asset":
        """Load a single canonical file or a mapping of verbatim backend files.

        Keys are a backend, family, or ``*``, optionally suffixed with ``:physics``
        or ``:render``. ``canonical`` must name a source (defaults to ``*``).
        Maps are keyed by source key and translate native names to canonical names.
        In strict mode, uncheckable or inconsistent supplied files are errors.
        ``repair="inertia"`` opts the canonical IR into collision-based repair.
        Hand-tuned supplied files are compared as authored and not rewritten.
        Eligible MJCF files reuse a disposable on-disk import cache validated
        against their local dependencies. Set ``UNIENV_SIM_DISABLE_IMPORT_CACHE=1``
        to force a native read.
        """
        if repair not in (None, "inertia"):
            raise ValueError(f"Unknown asset repair option {repair!r}")
        known, families, backends = _discover()
        if known_backends is not None:
            known = tuple(known_backends)
        allowed = set(known) | set(families) | {"*"}
        supplied = isinstance(source, Mapping)
        sources = dict(source) if supplied else {"*": source}
        for key in sources:
            base, _, role = key.partition(":") if isinstance(key, str) else (None, "", "")
            if base not in allowed or (base != key and role not in ("physics", "render")):
                raise ValueError(f"Invalid asset source key {key!r}. Known backends: {', '.join(sorted(known))}; "
                                 f"families: {', '.join(sorted(families))}; fallback: *; roles: physics, render")
        if canonical not in sources:
            raise ValueError(f"Canonical key {canonical!r} not found; select one of: {', '.join(sources)}")
        sources = {k: Path(p).expanduser().resolve() for k, p in sources.items()}
        maps = ({k: dict(v) for k, v in (joint_map or {}).items()}, {k: dict(v) for k, v in (body_map or {}).items()})
        unknown = (maps[0].keys() | maps[1].keys()) - sources.keys()
        if unknown:
            raise ValueError(f"Unknown source keys in name maps: {', '.join(sorted(unknown))}")
        imported = _read(sources[canonical], cached=True)
        ir = replace_ir(imported.ir, name=name) if name is not None else imported.ir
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
        asset._repair = repair
        asset._sources, asset._supplied, asset._canonical, asset._strict = sources, supplied, canonical, strict
        asset._joint_map, asset._body_map = maps
        asset._explicit_backends = known if known_backends is not None else None
        asset._diagnostics = (*imported.diagnostics, *repairs)
        asset._imports[canonical] = imported
        for key, path in sources.items():
            if not supplied:
                break
            try:
                result = imported if path == sources[canonical] else _read(path, cached=True)
                asset._imports[key] = result
                problems = compare(ir, result.ir, maps[0].get(key), maps[1].get(key),
                                   physics=not key.endswith(":render")) if key != canonical or any(key in m for m in maps) else ()
            except (AssetError, OSError) as exc:
                if isinstance(exc, AssetError) and exc.diagnostics:
                    detail = "; ".join(str(d) for d in exc.diagnostics)
                else:
                    detail = str(exc) or "asset could not be read"
                problems = (f"could not check supplied asset: {detail}",)
            asset._reports[key] = ConsistencyReport(key, not problems, problems)
            if problems:
                diagnostic = Diagnostic("error" if strict else "warning", "ASSET_INCONSISTENT",
                                        f"{key}: {'; '.join(problems)}", str(path))
                if strict:
                    raise AssetError(f"Asset {ir.name!r} has an inconsistent supplied file", (diagnostic,))
                asset._diagnostics += (diagnostic,)
                warnings.warn(str(diagnostic), UserWarning, stacklevel=2)
        return asset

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
    def ir(self) -> AssetIR:
        """Canonical IR with build-time overrides applied on first access."""
        return self._patched[0]

    @property
    def overrides(self) -> AssetOverrides:
        return self._overrides

    @property
    def diagnostics(self) -> Tuple[Diagnostic, ...]:
        return (*self._diagnostics, *self._patched[1])

    def export(self, target: str, out_dir: Union[str, Path], *, role: Optional[Role] = None) -> ExportResult:
        """Export the canonical IR with build-time overrides (never a hand-tuned source)."""
        result = get_exporter(target).export(self.ir, Path(out_dir), role=role)
        return replace(result, diagnostics=(*self.diagnostics, *result.diagnostics))

    def with_overrides(self, overrides: AssetOverrides) -> "Asset":
        """A new asset sharing the same sources and consistency reports."""
        from copy import copy

        asset = copy(self)
        asset.__dict__.pop("_patched", None)
        asset._overrides = merge_overrides(self._overrides, overrides)
        return asset

    def to_dict(self) -> dict:
        form = {"name": self.name, "overrides": self.overrides.to_dict()}
        if self._sources:
            form.update(sources={k: str(p) for k, p in self._sources.items()}, canonical=self._canonical,
                        strict=self._strict, joint_map=self._joint_map, body_map=self._body_map, supplied=self._supplied)
            if self._repair is not None:
                form["repair"] = self._repair
            if self._explicit_backends is not None:
                form["known_backends"] = list(self._explicit_backends)
        else:
            form["ir"] = self._canonical_ir.to_dict()
        return form

    @classmethod
    def from_dict(cls, data: dict) -> "Asset":
        overrides = AssetOverrides.from_dict(data["overrides"]) if "overrides" in data else None
        if "ir" in data:
            return cls(AssetIR.from_dict(data["ir"]), overrides=overrides)
        sources = data["sources"]
        canonical = data.get("canonical", "*")
        source = sources if data.get("supplied", True) else sources[canonical]
        return cls.load(source, canonical=canonical, strict=data.get("strict", True), overrides=overrides,
                        body_map=data.get("body_map"), joint_map=data.get("joint_map"), name=data.get("name"),
                        known_backends=data.get("known_backends"), repair=data.get("repair"))

    @property
    def sources(self) -> Mapping[str, Path]:
        return MappingProxyType(self._sources)

    def handle(self, backend: str, role: Optional[Role]) -> "AssetHandle":
        """Resolve source in backend, family, and wildcard order, role-specific first at each level."""
        if role not in (None, "physics", "render"):
            raise ValueError(f"invalid asset role: {role!r}")
        names = tuple(dict.fromkeys((backend, *(f for f, members in self._families.items() if backend in members), "*")))
        selected = next((k for n in names for k in ((f"{n}:{role}", n) if role else (n,))
                         if k in self._sources), None) if self._supplied else None
        return AssetHandle(self, backend, role, selected)


class AssetHandle:
    """Backend/role-specific lookup; no export happens until a file is requested."""

    def __init__(self, asset, backend, role, key):
        self._asset, self._backend, self._role, self._key = asset, backend, role, key
        self._results = {}

    @property
    def ir(self) -> AssetIR:
        return self._asset.ir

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
        return self._asset.sources.get(self._key)

    @property
    def joint_map(self) -> Mapping[str, str]:
        return MappingProxyType(self._asset._joint_map.get(self._key, {}))

    @property
    def body_map(self) -> Mapping[str, str]:
        return MappingProxyType(self._asset._body_map.get(self._key, {}))

    def _result(self, target, proxy):
        supplied = self.source_path
        # Direct plugin-native formats may not have exporters at all.
        native = target.strip().lower().lstrip(".")
        native = _FORMATS.get(native, native)
        spec = self._asset._backends.get(self._backend)
        roles = ((getattr(spec, self._role, None),) if self._role else
                 (getattr(spec, "physics", None), getattr(spec, "render", None)))
        accepted = {_FORMATS.get(t, t) for r in roles if r for t in r.asset_targets}
        if supplied and not proxy and native == _format(supplied) and (not accepted or native in accepted):
            return ExportResult(supplied, (supplied,))
        exporter = get_exporter(target)
        key = (exporter.target, proxy)
        if key not in self._results:
            # The canonical import's loss applies even without a supplied backend override.
            canonical = self._asset._imports.get(self._asset._canonical)
            ir, diagnostics, import_loss = self.ir, (), canonical.loss if canonical else LossReport()
            if supplied:
                source = self._asset._imports.get(self._key)
                if source is None:
                    raise AssetError("Cannot convert an unchecked supplied asset", (Diagnostic(
                        "error", "ASSET_SOURCE_UNCONVERTIBLE", f"No usable IR for {self._key}", str(supplied)),))
                if self._key != self._asset._canonical:
                    from ._rename import rename_ir

                    ir, diagnostics = apply_overrides(rename_ir(source.ir, self.joint_map, self.body_map), self.overrides)
                import_loss = source.loss
            result = _cache.export_cached(ir, exporter, self.role, proxy)
            self._results[key] = replace(result, loss=LossReport((*import_loss.entries, *result.loss.entries)),
                                         diagnostics=(*diagnostics, *result.diagnostics))
        return self._results[key]

    def file(self, target: str) -> Path:
        """Use the matching supplied file verbatim, or lazily convert/export through the cache."""
        return self._result(target, False).path

    def proxy(self, target: str) -> Path:
        """Request a separate export with cheap untextured proxy visuals."""
        return self._result(target, True).path

    def loss(self, target: str) -> LossReport:
        return self._result(target, False).loss

    @property
    def supplied(self) -> bool:
        """Whether resolution selected a supplied source (it may still need conversion)."""
        return self._key is not None

    @property
    def consistency(self) -> Optional[ConsistencyReport]:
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
