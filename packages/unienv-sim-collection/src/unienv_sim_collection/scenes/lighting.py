"""HDRI dome construction without renderer-specific scene branches."""

from collections.abc import Sequence
from math import tau
from pathlib import Path

from unienv_sim.scene import Choice, DomeLight, Lighting, Uniform, Value

_DEFAULT_ROTATION = Uniform(0, tau)


def hdri_lighting(
    refs: Sequence[str | Path], *, intensity: Value[float], rotation: Value[float] = _DEFAULT_ROTATION,
    background: bool = True,
) -> Lighting:
    """Light from a local lat-long HDRI or choose one per environment from ``refs``.

    A visible dome also supplies the background. Keeping one source avoids drawing
    the background and lighting textures independently. Availability and parity
    of textured skies are resolved by the world's renderer at build time.
    """
    paths = tuple(str(Path(ref).expanduser().resolve(strict=True)) for ref in refs)
    if not paths:
        raise ValueError("HDRI lighting needs one or more texture references")
    texture = paths[0] if len(paths) == 1 else Choice(paths)
    return Lighting(dome=DomeLight(texture=texture, intensity=intensity, rotation=rotation, visible=background), lights=())
