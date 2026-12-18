"""Integer-centred OpenCV camera rays and projection, shared across renderers."""
from functools import lru_cache
from math import pi, radians

import numpy as np

from ..scene.spec import Distortion

_PINHOLE = Distortion()


def read_mask(path, resolution):
    """Read an unscaled grayscale valid-pixel mask."""
    from PIL import Image

    with Image.open(path) as image:
        if image.format != "PNG" or image.mode not in ("1", "L") or image.size != tuple(resolution):
            raise ValueError(f"Lens mask must be a 1- or 8-bit grayscale PNG at resolution {resolution}")
        return np.asarray(image) != 0


@lru_cache(maxsize=64)
def _limit(model, coeff, degrees):
    if model not in ("none", "equidistant"):
        raise NotImplementedError(f"Lens model {model!r} is not implemented")
    count = 4 if model == "equidistant" else 0
    if len(coeff) != count or not np.isfinite(coeff).all():
        raise ValueError(f"{model} requires {count} finite distortion coefficients")
    limit = pi / 2
    if coeff:
        # The derivative is a quartic in theta^2. Only its first positive root matters.
        roots = np.polynomial.polynomial.polyroots([1, *(k * (2*i + 3) for i, k in enumerate(coeff))])
        limit = min([pi, *(np.sqrt(r.real) for r in roots if abs(r.imag) < 1.e-8 and r.real > 0)])
    if degrees is None:
        return limit
    if isinstance(degrees, bool) or not 0 < radians(degrees) <= limit:
        raise ValueError(f"max_angle must be within the monotonic range (0, {np.degrees(limit)}] degrees")
    return radians(degrees)


def angular_limit(distortion):
    """Largest invertible off-axis angle in radians, including user cropping."""
    return _limit(distortion.model, tuple(distortion.coefficients), distortion.max_angle)


def _calibration(resolution, intrinsics, distortion):
    size = tuple(resolution)
    k = intrinsics
    params = k.fx, k.fy, k.cx, k.cy
    if not np.isfinite(params).all() or min(k.fx, k.fy) <= 0:
        raise ValueError("Expected finite intrinsics with positive focal lengths")
    coeff = tuple(distortion.coefficients)
    limit = angular_limit(distortion)
    mask = distortion.mask
    if isinstance(mask, str):
        mask = _file_mask(mask, size)
    if mask is not None:
        if mask.shape != size[::-1] or mask.dtype != np.bool_:
            raise ValueError(f"Lens mask must be boolean with shape {size[::-1]}")
        mask = mask.tobytes()
    return size, params, coeff, limit, mask


@lru_cache(maxsize=16)
def _file_mask(path, size):
    return read_mask(path, size)


def _radius(theta, coeff):
    a, b, c, d = coeff
    t = theta * theta
    return theta * (1 + t * (a + t * (b + t * (c + t * d))))


@lru_cache(maxsize=16)
def _numpy_lut(size, params, coeff, limit, mask):
    w, h = size
    fx, fy, cx, cy = params
    x, y = np.meshgrid((np.arange(w) - cx) / fx, (np.arange(h) - cy) / fy)
    radius = np.hypot(x, y)
    if coeff:
        theta = np.minimum(radius, limit)
        a, b, c, d = coeff
        if any(coeff):
            for _ in range(8):
                t = theta * theta
                derivative = 1 + t * (3*a + t * (5*b + t * (7*c + t * 9*d)))
                theta = np.clip(theta - (_radius(theta, coeff) - radius) / np.maximum(derivative, 1e-14), 0, limit)
        valid = (radius <= _radius(limit, coeff)) & (np.abs(_radius(theta, coeff) - radius) <= 1e-7)
        scale = np.sin(theta) / np.where(radius == 0, 1, radius)
        z = np.where(theta == pi / 2, 0., np.cos(theta))
    else:
        valid = np.arctan(radius) <= limit
        scale = z = 1 / np.sqrt(1 + radius * radius)
    if mask is not None:
        valid &= np.frombuffer(mask, dtype=bool).reshape(h, w)
    dirs = np.stack((x * scale, y * scale, z), axis=-1).astype(np.float32)
    return dirs, valid


@lru_cache(maxsize=16)
def _device_lut(key, xp, device):
    return tuple(xp.asarray(array, device=device) for array in _numpy_lut(*key))


def rays(resolution, intrinsics, distortion=_PINHOLE, xp=np, *, device=None):
    """Return shared (do not modify) H×W×3 float32 unit rays and H×W bool validity.

    ``xp`` may be NumPy, torch or the output array's UniEnv compute backend.
    The inverse is solved in double precision once, not per render or per eye.
    """
    key = _calibration(resolution, intrinsics, distortion)
    if xp is np:
        return _numpy_lut(*key)
    if getattr(xp, '__name__', '') == 'torch':
        device = xp.empty(0, device=device).device
    return _device_lut(key, xp, device)


def rays_project(points, intrinsics, distortion=_PINHOLE):
    """Project OpenCV-frame points (..., 3) to (u, v); NaN outside the angular domain."""
    k = intrinsics
    coeff = tuple(distortion.coefficients)
    limit = angular_limit(distortion)
    if hasattr(points, 'detach'):
        import torch as xp

        if not points.is_floating_point():
            points = points.float()
    else:
        xp = np
        points = np.asarray(points)
    x, y, z = (points[..., i] for i in range(3))
    r = xp.hypot(x, y)
    theta = xp.arctan2(r, z)
    valid = (theta <= limit) & ((r > 0) | (z > 0))
    if coeff:
        scale = _radius(theta, coeff) / xp.where(r == 0, 1., r)
    else:
        valid = valid & (z > 0)
        scale = 1 / xp.where(valid, z, 1.)
    scale = xp.where(valid, scale, float('nan'))
    return xp.stack((x * scale * k.fx + k.cx, y * scale * k.fy + k.cy), -1)


def limited_camera(camera, rule):
    """Intersect a partial native lens domain with the authored angular domain."""
    from dataclasses import replace

    lens = camera.distortion
    if rule == "front":
        degrees = 90.
        bound = np.nextafter(degrees, 0.)
        description = "theta < 90 degrees"
    elif rule == "horizontal_radius":
        # Kit clips the normalized KB4 radius at the horizontal half-width,
        # including for anamorphic lenses. Invert within the monotonic domain.
        radius = camera.resolution[0] / (2 * camera.intrinsics.fx)
        lo, hi = 0., min(radians(100), _limit(lens.model, lens.coefficients, None))
        for _ in range(52):
            mid = .5 * (lo + hi)
            if _radius(mid, lens.coefficients) <= radius:
                lo = mid
            else:
                hi = mid
        degrees = bound = float(np.degrees(lo))
        description = "theta_d <= width / (2 * fx) and theta <= 100 degrees"
    else:
        raise ValueError(f"Unknown equidistant lens limit {rule!r}")
    effective = camera
    if radians(bound) < angular_limit(lens):
        effective = replace(camera, distortion=replace(lens, max_angle=bound))
    _, authored = rays(camera.resolution, camera.intrinsics, lens)
    _, valid = rays(camera.resolution, camera.intrinsics, effective.distortion)
    count = int(np.count_nonzero(authored & ~valid))
    return effective, {"backend_max_angle_deg": degrees, "backend_lens_rule": description,
                       "clipped_pixels": count, "clipped_fraction": count / max(1, int(authored.sum()))}
