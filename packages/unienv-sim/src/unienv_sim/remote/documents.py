"""Plain build data over RPC; canonical IR and native assets travel by file reference only."""
from collections.abc import Mapping
from dataclasses import asdict, replace
from functools import cached_property
from math import isfinite
from pathlib import Path, PurePath

import numpy as np

from ..assets.export_cache import export_cached
from ..assets.asset import _FORMATS, Asset, Assets, _format
from ..assets.loss_policy import verbatim_composition
from ..assets.convert import LossEntry, LossReport
from ..assets.exporters.ir_json import HostIRJSONExporter, read
from ..assets.overrides import AssetOverrides
from ..scene.sample import SceneSample


def scene_document(scene):
    def strip(e):
        return replace(e, asset=f"shared-cache:{e.name}")
    return replace(scene, backdrop=None, robots=tuple(map(strip, scene.robots)), objects=tuple(map(strip, scene.objects)),
                   deformables=tuple(map(strip, scene.deformables)),
                   splats=tuple(replace(spec, file=str(Path(spec.file).expanduser().absolute())) for spec in scene.splats),
                   slots=tuple(replace(s, choices=tuple(map(strip, s.choices))) for s in scene.slots)).to_dict()


def _kit_sdf_lock(asset):
    from ..assets._kit_sdf import authored_hulls

    # The tuple of identities in the IR isn't enough: an unchanged geometry
    # file can be opened under a manifest that no longer declares its overlay.
    return sorted((link, geom, digest) for (link, geom), digest in authored_hulls(asset).items())


def _require_kit_sdf_lock(asset, expected):
    if _kit_sdf_lock(asset) != [tuple(row) for row in expected]:
        raise ValueError(f"Hosted Kit SDF lock for {asset.name!r} differs from the client's verified colliders")


def archive_assets(spec, physics, visual, roles, *, target_versions=None):
    archive = {}
    bundles = {}
    for assets in (physics, visual):
        role = assets.role
        available = getattr(spec, role, None)
        targets = available.asset_targets if available is not None and role in roles else ()
        docs = archive[role] = {}
        by_handle = {}
        for name, handle in assets.items():
            if id(handle) in by_handle:
                docs[name] = by_handle[id(handle)]
                continue
            kitsdf = _kit_sdf_lock(handle._asset) if targets and role == "physics" and spec.name == "isaaclab" else None
            if (targets and role == "physics" and handle.composition is not None and
                    any(verbatim_composition(spec.name, role, _FORMATS.get(t, t)) for t in targets)):
                # The host runs the same realization and check, including for a
                # generated export. Do not replace the recipe with a bare file.
                handle.prepare()
                docs[name] = {"composition": handle.composition_document(), "backend": spec.name,
                              "graft": handle.ir.content_hash(), "realization": handle.composition.realization,
                              "replaying": handle.composition.replaying, "versions": target_versions}
                if quality := getattr(handle, 'export_quality', {}):
                    docs[name]['export_quality'] = quality
                if kitsdf is not None:
                    docs[name]["kit_sdf_lock"] = kitsdf
                by_handle[id(handle)] = docs[name]
                continue
            # A prepared ranked handle is already bound to this consumer and
            # target. Probing a different target can pick a different option.
            report = getattr(handle, "provenance", None)
            selected = next((t for t in targets if _FORMATS.get(t, t) == report.target), None) if report else None
            if selected is None and targets and handle.ir.deformable_rest is None:
                native = _format(handle.source_path) if handle.source_path is not None else None
                selected = next((t for t in targets if _FORMATS.get(t, t) == native), targets[0])
            if selected is not None and target_versions is not None:
                handle.for_target_versions(target_versions)
            files = {} if selected is None else {selected: str(handle.file(selected).absolute())}
            losses = {} if selected is None else {selected: [asdict(e) for e in handle.loss(selected).entries]}
            # Materializing the target can update the render IR and aliases.
            ir = handle.ir
            key = id(ir)
            if key not in bundles:
                bundles[key] = str(export_cached(ir, HostIRJSONExporter(), None, False).path.absolute())
            report = getattr(handle, "provenance", None)
            consistency = getattr(handle, "consistency", None)
            docs[name] = dict(ir=bundles[key], role=role, files=files, losses=losses, target=selected,
                              selection=report.to_metadata() if report is not None else None,
                              consistency_passed=bool(consistency is not None and consistency.ok),
                              ranked=getattr(handle, "ranked", True),
                              source_key=handle.source_key, source_path=str(handle.source_path.absolute()) if handle.source_path else None,
                              joint_map=dict(handle.joint_map), body_map=dict(handle.body_map), overrides=handle.overrides.to_dict())
            if quality := getattr(handle, 'export_quality', {}):
                docs[name]['export_quality'] = quality
            # MJCF limit reference and impedance are not part of the portable joint IR.
            stops = (role == 'physics' and spec.name == 'isaaclab-newton' and
                     handle.canonical_source_path is not None and _format(handle.canonical_source_path) == 'mjcf' and
                     any(j.type in ('revolute', 'prismatic') and j.limits and
                         isfinite(j.limits.lower) and isfinite(j.limits.upper) for j in ir.movable_joints))
            if role == 'physics' and (ir.spatial_tendon_drives or stops) and handle.canonical_source_path is not None:
                docs[name]['canonical_source_path'] = str(handle.canonical_source_path.absolute())
            if kitsdf:
                docs[name]["kit_sdf_manifest"] = str(handle._asset.manifest.path)
                docs[name]["kit_sdf_lock"] = kitsdf
            by_handle[id(handle)] = docs[name]
    return archive


class FileHandle:
    composition = None

    def __init__(self, doc, load_ir):
        self._doc = doc
        self._load_ir = load_ir
        self.role = doc["role"]
        self.target = doc["target"]
        self.export_quality = doc.get("export_quality", {})
        self.selection = doc["selection"]
        self.ranked = doc.get("ranked", True)  # Older senders used the strict policy for all scaled exports.
        self.consistency_passed = doc.get("consistency_passed", False)
        self.source_key = doc["source_key"]
        self.source_path = Path(doc["source_path"]) if doc["source_path"] else None
        canonical = doc.get('canonical_source_path')
        self.canonical_source_path = Path(canonical) if canonical is not None else None
        self.supplied = self.source_key is not None
        self.joint_map, self.body_map = doc["joint_map"], doc["body_map"]
        self.overrides = AssetOverrides.from_dict(doc["overrides"])

    @property
    def has_selection(self) -> bool:
        return self.selection is not None

    @property
    def selected_target(self) -> str | None:
        return self.target

    @property
    def native(self) -> bool:
        if (self.selection or {}).get("native", False):
            return True
        selected = self._doc["files"].get(self.target)
        return self.source_path is not None and selected == str(self.source_path)

    @cached_property
    def ir(self):
        return self._load_ir(self._doc["ir"])

    @cached_property
    def kit_sdf_asset(self):
        if expected := self._doc.get("kit_sdf_lock"):
            asset = Asset.load(self._doc["kit_sdf_manifest"])
            _require_kit_sdf_lock(asset, expected)
            return asset
        return None

    def file(self, target):
        try:
            path = Path(self._doc["files"][target])
        except KeyError:
            raise ValueError(f"Hosted {self.role} asset target {target!r} was not declared for the role") from None
        if not path.is_file():
            raise FileNotFoundError(f"Host cannot read {path}; mount the shared cache and supplied assets at the same paths")
        return path

    def loss(self, target):
        return LossReport(tuple(LossEntry(**e) for e in self._doc["losses"][target]))


def open_assets(archive):
    irs = {}

    def load(path):
        if path not in irs:
            irs[path] = read(path).ir
        return irs[path]

    handles = {}

    def open_handle(doc, role):
        if "composition" not in doc:
            handle = FileHandle(doc, load)
            # Check before passing this handle to anyone who may rebuild an
            # ordinary USD collider from the same IR.
            if doc.get("kit_sdf_lock"):
                _ = handle.kit_sdf_asset
            return handle
        cache_key = id(doc), role
        if cache_key in handles:
            return handles[cache_key]
        asset = Asset.from_dict(doc["composition"], replaying=doc["replaying"])
        if doc["backend"] == "isaaclab" and role == "physics":
            _require_kit_sdf_lock(asset, doc.get("kit_sdf_lock", ()))
        handle = asset.handle(doc["backend"], role, **doc.get("export_quality", {}))
        if doc["versions"] is not None:
            handle.for_target_versions(doc["versions"])
        handle.prepare()
        if handle.ir.content_hash() != doc["graft"] or handle.composition.realization != doc["realization"]:
            from ..assets.composition import CompositionMismatch

            raise CompositionMismatch(f"Host resolved a different composition for {asset.name!r}; check shared assets and versions")
        handles[cache_key] = handle
        return handle

    return tuple(Assets({name: open_handle(doc, role) for name, doc in archive[role].items()}, role)
                 for role in ("physics", "render"))


def pack_segmentation(table):
    if table is None:
        return None
    return ({level: list(values.items()) for level, values in table.labels.items()}, table.entities, [(list(key), value) for key, value in table.links.items()],
            [(list(key), value) for key, value in table.visuals.items()],
            [(list(key), value) for key, value in table.lookups.items()])


def open_segmentation(doc):
    from ..world.segmentation import SegmentationTable

    if doc is None:
        return None
    # IDs must agree across every renderer instance, even if its source
    # variant introduces visuals that another instance doesn't draw.
    table = SegmentationTable.__new__(SegmentationTable)
    labels, table.entities, links, visuals, lookups = doc
    table.labels = {level: dict(values) for level, values in labels.items()}
    table.links = {tuple(key): value for key, value in links}
    table.visuals = {tuple(key): value for key, value in visuals}
    table.lookups = {tuple(key): value for key, value in lookups}
    return table


def pack_sample(sample):
    def pack(value, key=None):
        if isinstance(value, Mapping):
            return {k: pack(v, k) for k, v in value.items()}
        if isinstance(value, np.ndarray) and value.dtype.kind in "OUS":
            def scalar(x):
                if x is not None and key == "texture" and isinstance(x, (str, PurePath)):
                    return str(Path(x).expanduser().absolute())
                return str(x) if isinstance(x, PurePath) else x
            return (value.shape, [scalar(x) for x in value.ravel().tolist()])
        return value
    return sample.phase, sample.env_ids, pack(sample.values)


def open_sample(doc):
    def unpack(value):
        if isinstance(value, Mapping):
            return {k: unpack(v) for k, v in value.items()}
        if isinstance(value, tuple):
            shape, values = value
            arr = np.empty(len(values), dtype=object)
            arr[:] = values
            return arr.reshape(shape)
        return value
    return SceneSample(doc[0], doc[1], unpack(doc[2]))


def _lighting_caps(capabilities):
    caps = asdict(capabilities)
    caps.pop("maps_exposure", None)
    # Leave the existing wire representation unchanged for other renderers.
    if caps.get("soft_shadow_lights") is None:
        caps.pop("soft_shadow_lights", None)
    if not caps.get("screen_space_dome_shadows"):
        caps.pop("screen_space_dome_shadows", None)
    return {key: sorted(value) if isinstance(value, (set, frozenset)) else value for key, value in caps.items()}


def pack_lighting(plans):
    """Send the authoritative rank selection and the rules it was evaluated against."""
    return {variant: dict(index=plan.selection.index, reason=plan.selection.reason,
                          consumer=plan.selection.consumer,
                          fallbacks=[asdict(item) for item in plan.selection.fallbacks],
                          capabilities=_lighting_caps(plan.capabilities))
            for variant, plan in plans.items()}


def open_lighting(doc, lighting, spec, *, num_envs, render_options=None):
    from ..scene.alternatives import Selection, as_alternatives
    from ..world.lighting import ResolvedLighting, evaluate, renderer_lighting_rules

    options = as_alternatives(lighting).options
    plans = {}
    caps = spec.render.capabilities
    for variant, row in doc.items():
        consumer = f"{spec.name}.{variant}"
        if variant not in caps.renderers or row["consumer"] != consumer:
            raise ValueError(f"Invalid hosted lighting consumer {row['consumer']!r}")
        native = caps.for_variant(variant).lighting
        index = row["index"]
        if type(index) is not int or not 0 <= index < len(options):
            raise ValueError(f"{consumer}: invalid hosted lighting option index {index!r}")
        option = options[index]
        rules = renderer_lighting_rules(spec, variant, num_envs, render_options or {})
        items = tuple(replace(item, consumer=consumer) for item in
                      evaluate(option.value, native, per_env=num_envs > 1, rules=rules))
        if _lighting_caps(native) != row["capabilities"] or [asdict(item) for item in items] != row["fallbacks"]:
            raise ValueError(f"{consumer}: lighting plans differ between task and host; use matching plugins and core revisions")
        plans[variant] = ResolvedLighting(Selection(consumer, index, option, items, row["reason"]), native,
                                          option_rules=rules)
    return plans
