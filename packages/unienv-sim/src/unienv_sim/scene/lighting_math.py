"""Photometric conversion and concrete authored lighting, independent of renderer policy."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from .dist import Choice, Dist, Fixed, Normal, Uniform
from .sample import DOME_FIELDS, LIGHT_FIELDS, pose_components
from .spec import (
    AnyLight,
    DiskLight,
    DistantLight,
    Lighting,
    PointLight,
    Pose,
    RectLight,
    SpotLight,
)

_KINDS = {DistantLight: "distant", PointLight: "point", SpotLight: "spot", RectLight: "rect", DiskLight: "disk"}


def light_kind(light: AnyLight) -> str:
    return _KINDS[type(light)]


def saturation_luminance(ev100: float) -> float:
    return 1.2 * math.exp2(ev100) if hasattr(math, "exp2") else 1.2 * 2. ** ev100


def diffuse_gain(lux, ev100: float):
    return lux / (math.pi * saturation_luminance(ev100))


def radiance_gain(nits, ev100: float):
    return nits / saturation_luminance(ev100)


def spot_exponent(angle: float, softness: float) -> float:
    """Cosine-power cone: 0 is flat and 1 reaches a Lambertian hemisphere at 90°."""
    return float(softness) * 90. / max(float(angle), 1e-6)


def spot_solid_angle(angle: float, softness: float) -> float:
    """Integral of the axis-normalized cosine-power profile over the cone, in sr."""
    n = spot_exponent(angle, softness) + 1.
    cos_cutoff = max(0., math.cos(math.radians(angle)))
    return 2*math.pi * (1. if cos_cutoff == 0 else -math.expm1(n * math.log(cos_cutoff))) / n


def candela(light: PointLight | RectLight | DiskLight) -> float:
    """On-axis luminous intensity (lumens per effective steradian)."""
    if isinstance(light, SpotLight):
        omega = spot_solid_angle(light.cone_angle, light.cone_softness)
    else:
        omega = math.pi if isinstance(light, (RectLight, DiskLight)) else 4*math.pi
    return float(light.power) / omega


def direction(pose: Pose):
    """World-space direction along the light's local -Z axis (wxyz quaternion)."""
    w, x, y, z = pose.quat
    return np.array((-2*(x*z+w*y), -2*(y*z-w*x), 2*(x*x+y*y)-1))

def temperature_rgb(kelvin: float):
    """Planckian locus (CIE 1931 xy, Kang et al.) to linear sRGB, peak normalized.

    Kelvin sets chromaticity, not strength. Out-of-gamut components are clipped;
    the locus approximation is defined from 1667 to 25000 K.
    """
    if not math.isfinite(kelvin) or kelvin <= 0:
        raise ValueError("Light temperature must be a positive finite kelvin value")
    t = min(25000., max(1667., kelvin))
    if t < 4000:
        x = -.2661239e9/t**3 - .2343580e6/t**2 + .8776956e3/t + .179910
    else:
        x = -3.0258469e9/t**3 + 2.1070379e6/t**2 + .2226347e3/t + .240390
    a, b, c, d = ((-1.1063814, -1.34811020, 2.18555832, -.20219683) if t < 2222 else
                  (-.9549476, -1.37418593, 2.09137015, -.16748867) if t < 4000 else
                  (3.0817580, -5.87338670, 3.75112997, -.37001483))
    y = ((a*x + b)*x + c)*x + d
    matrix = np.array(((3.2404542, -1.5371385, -.4985314), (-.9692660, 1.8760108, .0415560),
                       (.0556434, -.2040259, 1.0572252)))
    rgb = np.maximum(0, matrix @ (x/y, 1., (1-x-y)/y))
    return tuple(rgb / rgb.max())

def _representative(value):
    if isinstance(value, Fixed):
        return value.value
    if isinstance(value, Choice):
        return value.options[0 if value.p is None else int(np.argmax(value.p))]
    if isinstance(value, Uniform):
        return (np.asarray(pose_components(value.low)) + pose_components(value.high)) * .5
    if isinstance(value, Normal):
        low = -np.inf if value.low is None else pose_components(value.low)
        high = np.inf if value.high is None else pose_components(value.high)
        return np.clip(pose_components(value.mean), low, high)
    if isinstance(value, Dist):
        return value.sample(np.random.default_rng(0), 1)[0]
    return value


def _concrete(spec, values, row, keys):
    if spec is None:
        return None
    fields = {}
    for k in keys:
        source = getattr(spec, k, None)
        if source is None and k not in values:
            continue
        v = values[k][row] if k in values else _representative(source)
        if k == "temperature_k" and v == 0.:
            v = None
        elif k in {"color", "size"}:
            v = tuple(v)
        if k == "pose" and (not isinstance(v, Pose) or isinstance(source, Dist)):
            pose = np.asarray(pose_components(v), dtype=float)
            q = pose[3:]
            n = np.linalg.norm(q)
            if not np.isfinite(pose).all() or not np.isfinite(n) or n == 0.:
                raise ValueError(f"Light {spec.name!r} needs a finite pose and nonzero quaternion")
            v = Pose(tuple(pose[:3]), tuple(q / n))
        fields[k] = v.item() if isinstance(v, np.generic) else v
    return replace(spec, **fields)


def sampled_lighting(lighting: Lighting, values, row: int = 0):
    """Read a concrete authored rig from one option's draws (no fallbacks)."""
    return replace(lighting,
                   background=_concrete(lighting.background, values.get("background", {}), row,
                                        ("texture", "rotation", "intensity")),
                   dome=_concrete(lighting.dome, values.get("dome", {}), row, ("texture", *DOME_FIELDS)),
                   lights=tuple(_concrete(light, values.get("lights", {}).get(light.name, {}), row,
                                          LIGHT_FIELDS)
                                for light in lighting.lights))
