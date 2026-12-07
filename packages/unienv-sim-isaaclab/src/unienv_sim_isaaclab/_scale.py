"""Uniform scene-instance scaling, before the native USD parser sees the asset."""
from dataclasses import dataclass

import numpy as np

from unienv_sim.assets import get_exporter
from unienv_sim.assets._cache import export_cached
from unienv_sim.assets._scale import scale_ir
from unienv_sim.scene.dist import Dist, Fixed
from unienv_sim.state.layout import slot_asset_key


def factor(value, key, backend):
    if isinstance(value, Fixed):
        value = value.value
    if isinstance(value, Dist):
        raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} is structural; per-environment distributions are unsupported")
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
    body_map = joint_map = {}
    supplied = False

    def file(self, target):
        return export_cached(self.ir, get_exporter(target), self.role, False).path


def scaled(handle, scale, key):
    if scale == 1.:
        return handle
    if handle.supplied:
        raise NotImplementedError(f"Isaac Lab: scaling verbatim native USD for {key!r} is unsupported; use the canonical export")
    return ScaledAsset(scale_ir(handle.ir, scale, preserve_density=True), handle.role)
