"""G13 checks for authored camera calibration, not per-unit calibration claims."""
from math import isfinite

import numpy as np

from ..ref import parse_ref
from ..spec import _check_id_kind, _exact_ref, _mapping, _string


DISTORTION = {"none": 0, "brown_conrady": 5, "inverse_brown_conrady": 5,
              "rational_polynomial": 8, "equidistant": 4}


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _vector(value, length):
    return isinstance(value, list) and len(value) == length and all(map(_number, value))


def _frame(value, frames, field):
    name = _string(value, field)
    if name not in frames:
        raise ValueError(f"{field} names absent frame {name!r}")
    return name


def calibration(asset, poses, data):
    camera = _mapping(data, "metadata.camera")
    interface = asset.interface
    if interface is None or interface.role != "camera" or asset.ir.movable_joints:
        raise ValueError("A camera requires a rigid asset with a camera interface")
    frames = interface.frames
    if camera.get("optical_axes") != "right_down_forward":
        raise ValueError("camera.optical_axes must be 'right_down_forward'")
    sensors = _mapping(camera.get("sensors"), "camera.sensors")
    if not sensors:
        raise ValueError("Declare at least one camera sensor")
    optics, counts = {}, {}
    for name, sensor in sensors.items():
        field = f"camera.sensors.{name}"
        sensor = _mapping(sensor, field)
        optics[name] = _frame(sensor.get("frame"), frames, f"{field}.frame")
        default = _string(sensor.get("default_mode"), f"{field}.default_mode")
        modes = sensor.get("modes")
        if not isinstance(modes, list):
            raise ValueError(f"{field}.modes must be an array of tables")
        seen = set()
        for mode in modes:
            mode = _mapping(mode, f"{field}.modes entry")
            mode_name = _string(mode.get("name"), f"{field}.modes.name")
            if mode_name in seen:
                raise ValueError(f"{field} has duplicate mode {mode_name!r}")
            seen.add(mode_name)
            label = f"{field}.modes.{mode_name}"
            size = mode.get("resolution")
            if not isinstance(size, list) or len(size) != 2 or any(type(x) is not int or x <= 0 for x in size):
                raise ValueError(f"{label}.resolution must be positive integer [width, height]")
            fps, k = mode.get("fps"), mode.get("fx_fy_cx_cy")
            if not _number(fps) or fps <= 0 or not _vector(k, 4) or min(k[:2]) <= 0:
                raise ValueError(f"{label} requires positive fps and finite [fx, fy, cx, cy] with positive focal lengths")
            distortion = _mapping(mode.get("distortion"), f"{label}.distortion")
            model = _string(distortion.get("model"), f"{label}.distortion.model")
            if model not in DISTORTION or not _vector(distortion.get("coefficients"), DISTORTION[model]):
                raise ValueError(f"{label}.distortion has an unknown model or wrong coefficient count")
            if "max_angle" in distortion:
                angle = distortion["max_angle"]
                if not _number(angle) or not 0 < angle <= 180:
                    raise ValueError(f"{label}.distortion.max_angle must be in (0, 180] degrees")
            if "mask" in distortion:
                from unienv_sim.cameras.calibration import package_mask

                if asset.manifest is None:
                    raise ValueError(f"{label}.distortion.mask needs a camera package")
                package_mask(asset.manifest.path.parent, distortion["mask"], size)
            _string(mode.get("source"), f"{label}.source")
        if default not in seen:
            raise ValueError(f"{field}.default_mode must name an authored mode")
        counts[name] = len(seen)
    if (mount := camera.get("mount")) is not None or "mount" in frames:
        mount = _mapping(mount, "camera.mount")
        if mount.get("frame") != "mount" or "mount" not in frames:
            raise ValueError("camera.mount must describe the mechanical interface frame 'mount'")
        if "mount" in optics.values():
            raise ValueError("Use distinct mechanical mount and optical frame names")
        _string(mount.get("description"), "camera.mount.description")
    evidence = {"optical_frames": optics, "mode_counts": counts}
    if (stereo := camera.get("stereo")) is not None:
        stereo = _mapping(stereo, "camera.stereo")
        left = _frame(stereo.get("left"), optics, "camera.stereo.left")
        right = _frame(stereo.get("right"), optics, "camera.stereo.right")
        baseline = stereo.get("baseline_m")
        _string(stereo.get("source"), "camera.stereo.source")
        if left == right or not _number(baseline) or baseline <= 0:
            raise ValueError("Stereo requires two different sensors and a positive baseline in metres")
        measured = float(np.linalg.norm(poses[optics[right]][:3, 3] - poses[optics[left]][:3, 3]))
        if not np.isclose(baseline, measured, rtol=1.e-4, atol=1.e-6):
            raise ValueError(f"Stereo optical frames are {measured:.8g} m apart, not {baseline:.8g} m")
        evidence["baseline_m"] = measured
    return evidence


def accessory(frames, mount):
    mount = _mapping(mount, "metadata.camera_mount")
    name = _frame(mount.get("frame"), frames, "camera_mount.frame")
    ref = _exact_ref(mount.get("package"), "camera_mount.package")
    _check_id_kind(parse_ref(ref).id, "camera")
    return {"frame": name, "package": ref, "sensor": _string(mount.get("sensor"), "camera_mount.sensor")}
