"""Uniform scene-instance scaling, before the native USD parser sees the asset."""
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

import numpy as np
from unienv_sim.assets import AssetOverrides, get_exporter
from unienv_sim.assets.export_cache import export_cached
from unienv_sim.assets.handles import AdapterAssetHandle
from unienv_sim.assets.loss_policy import transport_rules
from unienv_sim.assets.scaling import scale_ir
from unienv_sim.assets.source_selection import loss_fallbacks
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.scene.dist import Dist, Fixed
from unienv_sim.state.layout import slot_asset_key
from unienv_sim.world._runtime_writes import scale_refusal


def factor(value, key, backend):
    if isinstance(value, Fixed):
        value = value.value
    if isinstance(value, Dist):
        raise scale_refusal(backend, key)
    values = np.asarray(value)
    if values.shape not in ((), (3,)) or values.dtype.kind not in "iuf" or not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} must be a positive finite scalar or Vec3")
    scale = float(values.flat[0])
    if not (values == scale).all():
        raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} must be uniform; anisotropic Vec3 is unsupported")
    return scale


def scene_scales(scene, backend):
    objects = [(obj.name, obj) for obj in scene.objects]
    objects += [(slot_asset_key(slot.name, obj.name), obj) for slot in scene.slots for obj in slot.choices]
    return {key: factor(obj.scale, key, backend) for key, obj in objects}


@dataclass(frozen=True)
class ScaledAsset:
    """Scale IR and use the same cached USD exporter as the unscaled asset.

    Baking lengths (instead of a parent transform) gives both physics readers
    the correct joint coordinates, mass and inertia in their native units.
    A supplied native override is not silently swapped for a generated asset.
    """
    ir: object
    role: str
    consumer: str
    key: str
    decisions: dict = field(default_factory=dict, repr=False, compare=False)
    export_quality: dict = field(default_factory=dict, repr=False, compare=False)
    canonical_source_path: Path | None = None  # native MJCF stop parameters survive uniform scaling
    ranked: bool = True
    body_map = joint_map = MappingProxyType({})
    supplied = native = False
    source_key = source_path = selected_target = None
    has_selection = consistency_passed = False
    composition = None
    overrides: AssetOverrides = field(default_factory=AssetOverrides, compare=False, repr=False)

    def file(self, target):
        if target not in self.decisions:
            from dataclasses import replace

            backend = self.consumer.split(":", 1)[0].split(".", 1)[0]
            result = export_cached(self.ir, get_exporter(target), self.role, False, **self.export_quality)
            restore = transport_rules(backend, self.role, target, self.ir)
            items = tuple(replace(item, subject_id=f"entity/{self.key}/{item.subject_id}")
                          for item in loss_fallbacks(result.loss, self.role, restored=restore, consumer=self.consumer,
                                                     ranked=self.ranked))
            if refused := tuple(item for item in items if item.category == "refused"):
                raise SelectionError(f"{self.consumer}: scaled asset {self.key!r}: " + "; ".join(map(str, refused)),
                                     items=refused)
            self.decisions[target] = result.path, items
        return self.decisions[target][0]


def scaled(handle: AdapterAssetHandle, scale, key, consumer) -> AdapterAssetHandle:
    if scale == 1.:
        return handle
    # A supplied source that still needs conversion (e.g. a wildcard MJCF) is
    # scaled through its imported IR; only a file consumed verbatim is refused.
    if handle.native:
        raise NotImplementedError(f"Isaac Lab: scaling verbatim native USD for {key!r} is unsupported; use the canonical export")
    return ScaledAsset(scale_ir(handle.ir, scale, preserve_density=True), handle.role, consumer, key,
                       ranked=getattr(handle, "ranked", True), export_quality=getattr(handle, "export_quality", {}),
                       canonical_source_path=getattr(handle, "canonical_source_path", None))
