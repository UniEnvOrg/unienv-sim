"""HDRI dome construction without renderer-specific scene branches."""

from collections.abc import Sequence
from math import isfinite, radians, tau
from pathlib import Path

from unienv_sim.scene import Choice, DomeLight, Lighting, Uniform, Value

from ._media import package_media

_DEFAULT_ROTATION = Uniform(0, tau)


def hdri_lighting(
    refs: Sequence[str | Path], *, intensity: Value[float], rotation: Value[float] | None = None,
    background: bool = True,
) -> Lighting:
    """Light from local lat-long images or ``hf://`` / ``local://`` HDRI packages.

    A visible dome also supplies the background. Keeping one source avoids drawing
    the background and lighting textures independently. Availability and parity
    of textured skies are resolved by the world's renderer at build time.
    With no explicit rotation, use the package's curated +Z angle (or the
    usual uniform yaw for images that do not declare one). Multiple images
    with different defaults need an explicit shared rotation or distribution.
    """
    paths, preferred = [], []
    for ref in refs:
        if isinstance(ref, str) and ref.startswith(("hf://", "local://")):
            path, data = package_media(ref, "hdri")
            degrees = data.get("rotation_deg")
            if degrees is not None and (type(degrees) not in (int, float) or not isfinite(degrees)):
                raise ValueError(f"{ref} has an invalid metadata.rotation_deg")
            preferred.append(None if degrees is None else radians(degrees))
        else:
            path = Path(ref).expanduser().resolve(strict=True)
            preferred.append(None)
        paths.append(str(path))
    if not paths:
        raise ValueError("HDRI lighting needs one or more texture references")
    if rotation is None:
        if len(set(preferred)) > 1:
            # Rotation and texture are independently sampled DomeLight fields.
            raise ValueError("HDRI refs have different default rotations; pass an explicit rotation in radians")
        rotation = _DEFAULT_ROTATION if preferred[0] is None else preferred[0]
    texture = paths[0] if len(paths) == 1 else Choice(tuple(paths))
    return Lighting(dome=DomeLight(texture=texture, intensity=intensity, rotation=rotation, visible=background), lights=())
