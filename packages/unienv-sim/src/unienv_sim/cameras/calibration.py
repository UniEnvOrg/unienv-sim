"""Import physical camera modes and OpenCV, Kalibr and ROS fisheye calibrations."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..scene.spec import CameraSpec, Distortion, Intrinsics
from .lens import rays, read_mask


def package_mask(root, name, resolution):
    """Load only PNGs within this package, never a sibling or an absolute path."""
    root = Path(root).resolve()
    if not isinstance(name, str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError("Camera mask must be a package-relative PNG path")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Camera mask {name!r} is not a file in the package")
    try:
        return read_mask(path, resolution)
    except OSError as exc:
        raise ValueError(f"Cannot read camera mask {name!r}: {exc}") from exc


@dataclass(frozen=True)
class Calibration:
    """One unrectified stream. Preserve the vendor or nominal source when publishing a mode."""
    resolution: tuple[int, int]
    intrinsics: Intrinsics
    distortion: Distortion
    source: str

    def __post_init__(self):
        if len(self.resolution) != 2 or any(type(n) is not int or n <= 0 for n in self.resolution):
            raise ValueError("Calibration requires positive integer width and height")
        rays(self.resolution, self.intrinsics, self.distortion)

    def camera(self, name, **overrides):
        """Create a camera, with optional mount, pose and output selectors."""
        defaults = {"resolution": self.resolution, "intrinsics": self.intrinsics, "distortion": self.distortion}
        return CameraSpec(name, **{**defaults, **overrides})


def sensor_camera(asset_ref, sensor, *, entity, mode, name, frame, **overrides):
    from ..assets import Asset, Frame
    from ..assets.manifest import read_local_package

    asset = asset_ref if isinstance(asset_ref, Asset) else Asset.load(asset_ref)
    if asset.manifest is None:
        raise ValueError("from_sensor requires a camera package with [metadata.camera]")
    root = asset.manifest.path.parent
    _, data = read_local_package(root)
    camera = data.get('metadata', {}).get('camera', {})
    if camera.get('optical_axes') != 'right_down_forward':
        raise ValueError("Expected metadata.camera with optical_axes = 'right_down_forward'")
    sensors = camera['sensors']
    if sensor not in sensors:
        raise ValueError(f"Unknown sensor {sensor!r}; available: {sorted(sensors)}")
    stream = sensors[sensor]
    mode = stream['default_mode'] if mode is None else mode
    modes = {m['name']: m for m in stream['modes']}
    if mode not in modes:
        raise ValueError(f"Unknown mode {mode!r} for {sensor!r}; available: {sorted(modes)}")
    m = modes[mode]
    size = tuple(m['resolution'])
    lens = dict(m['distortion'])
    if 'mask' in lens:
        lens['mask'] = package_mask(root, lens['mask'], size)
    calibration = Calibration(size, Intrinsics(*m['fx_fy_cx_cy']), Distortion(**lens), m['source'])
    if not isinstance(frame, Frame):
        key = stream['frame'] if frame is None else frame
        frames = {f.name: f for f in asset.ir.frames}
        if asset.interface is not None:
            frames.update(asset.interface.frames)
        if key not in frames:
            raise ValueError(f"Unknown optical frame {key!r}; pass the assembly's Frame for a grafted camera")
        frame = frames[key]
    overrides.setdefault('mount', (entity, frame.link))
    overrides.setdefault('pose', frame.origin)
    return calibration.camera(f'{entity}_{sensor}' if name is None else name, **overrides)


def _vector(value):
    if isinstance(value, dict):
        value = value['data']
    return np.asarray(value, dtype=float).ravel()


def read_calibration(path, *, sensor=None, source=None) -> Calibration:
    """Read an OpenCV fisheye YAML/JSON, Kalibr camchain or ROS CameraInfo.

    For untagged OpenCV files, supply only files exported by ``cv2.fisheye``:
    the four numbers alone cannot distinguish KB4 from a four-term pinhole fit.
    ``sensor`` selects a Kalibr stream (default ``cam0``).
    """
    path = Path(path)
    text = path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() == '.json':
        data = json.loads(text)
    else:
        import yaml

        # OpenCV FileStorage uses a nonstandard directive and a local matrix tag.
        data = yaml.safe_load(text.removeprefix('%YAML:1.0').replace('!!opencv-matrix', ''))
    if sensor is not None or 'cam0' in data:
        key = sensor or 'cam0'
        if key not in data:
            raise ValueError(f"No calibration for sensor {key!r}")
        data = data[key]
    model = data.get('distortion_model', data.get('model'))
    if model is None and data.get('camera_model') in ('fisheye', 'equidistant'):
        model = data['camera_model']
    if model is None and ('camera_matrix' in data or 'K' in data) and 'camera_model' not in data:
        model = 'fisheye'  # untagged OpenCV FileStorage
    if model not in ('equidistant', 'fisheye', 'opencv_fisheye') or data.get('camera_model', 'pinhole') not in (
            'pinhole', 'fisheye', 'equidistant'):
        raise NotImplementedError(f"Camera model {data.get('camera_model')!r}, distortion {model!r} not implemented")
    size = data.get('resolution', data.get('image_size'))
    if size is None:
        size = (data.get('image_width', data.get('width')), data.get('image_height', data.get('height')))
    if 'intrinsics' in data:
        k = Intrinsics(*data['intrinsics'])
    else:
        matrix = _vector(data.get('camera_matrix', data.get('K', data.get('k')))).reshape(3, 3)
        if not np.array_equal(matrix[[0, 1, 2, 2, 2], [1, 0, 0, 1, 2]], [0, 0, 0, 0, 1]):
            raise NotImplementedError("Skewed or non-canonical camera matrix not implemented")
        k = Intrinsics(*matrix[[0, 1, 0, 1], [0, 1, 2, 2]].tolist())
    coeff = _vector(data.get('distortion_coefficients', data.get('distortion_coeffs', data.get('D', data.get('d')))))
    if coeff.size != 4:
        raise NotImplementedError(f"Expected four KB4 coefficients; {coeff.size}-term distortion not implemented")
    return Calibration(tuple(size), k, Distortion('equidistant', tuple(coeff.tolist())),
                       source or data.get('source') or str(path))
