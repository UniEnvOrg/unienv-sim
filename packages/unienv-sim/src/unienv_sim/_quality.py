"""Export quality settings. Presets are caps, never requests to add detail."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

Quality = Literal['lossless', 'ultra', 'high', 'medium', 'low']


@dataclass(frozen=True)
class Preset:
    triangles_cm2: int
    min_triangles: int
    pixels_m: int
    min_pixels: int
    corners: int
    crease_degrees: int


# Triangle densities are per square centimetre. Lossless bypasses processing.
PRESETS = {
    'lossless': None,
    'ultra': Preset(200, 20_000, 16384, 512, 64, 10),
    'high': Preset(50, 5_000, 8192, 256, 48, 10),
    'medium': Preset(10, 2_000, 4096, 256, 24, 20),
    'low': Preset(2, 500, 2048, 256, 12, 20),
}


_LOSSLESS_ONLY = ContextVar('lossless_export_only', default=False)


@contextmanager
def lossless_exports():
    """Reject reduced artifacts inside asset release verification/publication."""
    token = _LOSSLESS_ONLY.set(True)
    try:
        yield
    finally:
        _LOSSLESS_ONLY.reset(token)


def validate_quality(visual_quality, collision_quality):
    if _LOSSLESS_ONLY.get() and (visual_quality, collision_quality) != ('lossless', 'lossless'):
        raise ValueError('Asset release checks require lossless visual and collision quality')
    for name, value in (('visual_quality', visual_quality), ('collision_quality', collision_quality)):
        if not isinstance(value, str) or value not in PRESETS:
            raise ValueError(f'{name} must be one of {", ".join(PRESETS)}; got {value!r}')


def simplifier(visual_quality, collision_quality, proxy_visuals=False):
    validate_quality(visual_quality, collision_quality)
    if proxy_visuals and _LOSSLESS_ONLY.get():
        raise ValueError('Asset release checks cannot use proxy visuals')
    if visual_quality == collision_quality == 'lossless' and not proxy_visuals:
        return None
    try:
        opt = _load_simplifier()
    except (ImportError, OSError, AttributeError) as exc:
        if proxy_visuals and visual_quality == collision_quality == 'lossless':
            return None  # Legacy callers can still request untextured visuals.
        raise ImportError('Non-lossless export quality requires unienv-sim[export-quality]') from exc
    return opt


@lru_cache(maxsize=1)
def _load_simplifier():
    # meshoptimizer 0.2.30a0 registers simplify but omits the ctypes
    # signature for simplifyWithAttributes. Declare it as in bundled 0.22.
    import ctypes as c
    import meshoptimizer
    from meshoptimizer._loader import lib

    uint_p, float_p = c.POINTER(c.c_uint), c.POINTER(c.c_float)
    fn = lib.meshopt_simplifyWithAttributes
    fn.argtypes = [uint_p, uint_p, c.c_size_t, float_p, c.c_size_t, c.c_size_t,
                   float_p, c.c_size_t, float_p, c.c_size_t, c.POINTER(c.c_ubyte),
                   c.c_size_t, c.c_float, c.c_uint, float_p]
    fn.restype = c.c_size_t
    return meshoptimizer


def validate_floor(name, value):
    if value is not None and (not isinstance(value, str) or value not in PRESETS):
        raise ValueError(f'{name} must be one of {", ".join(PRESETS)}; got {value!r}')


def quality_floor(requested, floor):
    """Never lower the requested quality to meet a floor."""
    if floor is None:
        return requested
    order = tuple(PRESETS)
    return min((requested, floor), key=order.index)


def scene_quality_floors(entity):
    return (getattr(entity, 'min_visual_quality', None), getattr(entity, 'min_collision_quality', None))


def quality_details(requested, floors, effective):
    return '; '.join(f'{kind}: requested {request}, floor {floor or "none"}, effective {actual}'
                     for kind, request, floor, actual in zip(('visual', 'collision'), requested, floors, effective))


def scene_quality(scene, entity=None, *, apply_floors=True):
    """Resolve the two independently inheritable settings for a scene entity."""
    requested = tuple(getattr(scene, key) if (value := getattr(entity, key, None)) is None else value
                      for key in ('visual_quality', 'collision_quality'))
    validate_quality(*requested)
    if not apply_floors:
        return requested
    floors = scene_quality_floors(entity)
    for name, floor in zip(('min_visual_quality', 'min_collision_quality'), floors):
        validate_floor(name, floor)
    return tuple(quality_floor(tier, floor) for tier, floor in zip(requested, floors))


def quality_kwargs(visual_quality, collision_quality, *, static=False):
    """Keep the lossless call signature compatible with existing exporter plugins."""
    validate_quality(visual_quality, collision_quality)
    if visual_quality == collision_quality == 'lossless':
        return {}
    return dict(visual_quality=visual_quality, collision_quality=collision_quality,
                **({'static': True} if static and collision_quality != 'lossless' else {}))
