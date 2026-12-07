"""Application-defined camera calibrations, resolved before a renderer sees the scene."""

from dataclasses import replace
from math import isfinite
from numbers import Integral
from typing import Tuple

from .spec import CameraSpec, Intrinsics, SceneSpec

_PRESETS: dict[str, tuple[Intrinsics, tuple[int, int]]] = {}


def register_intrinsics_preset(name: str, intrinsics: Intrinsics, resolution: Tuple[int, int]) -> None:
    """Register a process-local pinhole calibration for an exact ``(width, height)``.

    Identical registrations are idempotent. Conflicting calibrations for the same name
    are rejected. There are no built-in presets and no implicit scaling or cropping.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("An intrinsics preset needs a non-empty name")
    if len(resolution) != 2 or any(isinstance(n, bool) or not isinstance(n, Integral) or n <= 0 for n in resolution):
        raise ValueError("Preset resolution must be a positive (width, height) in pixels")
    if (not isinstance(intrinsics, Intrinsics) or
            not all(isfinite(x) for x in (intrinsics.fx, intrinsics.fy, intrinsics.cx, intrinsics.cy)) or
            min(intrinsics.fx, intrinsics.fy) <= 0):
        raise ValueError("Preset intrinsics must be finite with positive focal lengths")
    preset = replace(intrinsics), tuple(resolution)
    if _PRESETS.setdefault(name, preset) != preset:
        raise ValueError(f"Intrinsics preset {name!r} is already registered with a different calibration")


def resolve_intrinsics_presets(scene: SceneSpec) -> SceneSpec:
    cameras = []
    resolved = False
    for camera in scene.cameras:
        name = camera.intrinsics
        if isinstance(name, str):
            if name not in _PRESETS:
                available = ", ".join(repr(key) for key in sorted(_PRESETS)) or "(none)"
                raise ValueError(f"Camera {camera.name!r}: unknown intrinsics preset {name!r}; registered: {available}")
            intrinsics, resolution = _PRESETS[name]
            if tuple(camera.resolution) != resolution:
                raise ValueError(f"Camera {camera.name!r}: intrinsics preset {name!r} requires resolution "
                                 f"{resolution}, got {camera.resolution}")
            camera = replace(camera, intrinsics=replace(intrinsics))
            resolved = True
        cameras.append(camera)
    return replace(scene, cameras=cameras) if resolved else scene


def is_valid_pinhole_camera(camera: CameraSpec) -> bool:
    """Whether a resolved camera has finite pinhole parameters and valid clipping."""
    k = camera.intrinsics
    return (not isinstance(k, str) and all(map(isfinite,
        (k.fx, k.fy, k.cx, k.cy, camera.near, camera.far)))
        and 0 < camera.near < camera.far and min(k.fx, k.fy) > 0)
