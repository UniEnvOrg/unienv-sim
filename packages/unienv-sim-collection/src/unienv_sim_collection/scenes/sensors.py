"""Legacy ZED pinhole calibrations and a visual-only goal marker."""

from collections.abc import Mapping, Sequence
from math import radians, tan
from typing import Literal

from unienv_sim.scene import (
    CameraOutput,
    CameraSpec,
    Intrinsics,
    Pose,
    Value,
    register_intrinsics_preset,
)

from .table import Region

ZedModel = Literal["zed_mini", "zed2i_wide", "zed2i_narrow"]
ZedResolution = Literal["HD2K", "HD1080", "HD720", "WVGA"]
_RESOLUTIONS = {"HD2K": (2208, 1242), "HD1080": (1920, 1080), "HD720": (1280, 720), "WVGA": (672, 376)}
# Vertical FOV, far clip, and real minimum depth; the last is not the near raster clip.
_MODELS = {
    "zed_mini": ((46, 40, 52, 54), 20.0, 0.1),
    "zed2i_wide": ((61, 54, 68, 71), 20.0, 0.3),
    "zed2i_narrow": ((36, 31, 41, 43), 35.0, 1.5),
}

for _model, (_fovs, _far, _min_depth) in _MODELS.items():
    for (_mode, (_w, _h)), _fov in zip(_RESOLUTIONS.items(), _fovs):
        _f = (_h / 2) / tan(radians(_fov) / 2)
        register_intrinsics_preset(f"collection.{_model}.{_mode}", Intrinsics(_f, _f, _w / 2, _h / 2), (_w, _h))


def zed_camera(
    world, name: str, model: ZedModel, *, pose: Value[Pose] | None = None, mount: tuple[str, str] | None = None,
    outputs: Sequence[CameraOutput] | Mapping[CameraOutput, str | None] = ("rgb", "depth"),
    resolution: ZedResolution = "HD720", owner=None,
) -> CameraSpec:
    """Add a pinhole ZED camera with exact legacy intrinsics at the selected resolution.

    Depth is geometric distance along the camera's Z axis. The model's physical
    minimum depth does not clip the RGB image or mask the depth output.
    """
    if model not in _MODELS or resolution not in _RESOLUTIONS:
        raise ValueError(f"Unknown ZED model or calibration: {model!r}, {resolution!r}")
    camera = CameraSpec(name, _RESOLUTIONS[resolution], f"collection.{model}.{resolution}",
                        pose=Pose() if pose is None else pose, mount=mount,
                        outputs=dict(outputs) if isinstance(outputs, Mapping) else dict.fromkeys(outputs),
                        near=0.01, far=_MODELS[model][1])
    world.scene.add_camera(camera, owner="base" if owner is None else owner)
    return camera


def goal_marker(world, source, *, owner: str) -> None:
    """Draw a persistent named debug sphere at a Pose, Region centre or XYZ array.

    Call after opting into a viewer or ``rgb_debug``; no scene entity or collider
    is created. Drawing with the same owner replaces the previous marker.
    """
    if isinstance(source, Region):
        x, y, z = source.pose.position
        source = (x, y, z + source.height)
    elif isinstance(source, Pose):
        source = source.position
    world.viz.clear(owner)
    world.viz.sphere(source, 0.03, color=(0.22, 0.88, 0.28, 0.85), persistent=True, name=owner)
