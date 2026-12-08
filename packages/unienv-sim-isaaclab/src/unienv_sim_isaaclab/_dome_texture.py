"""Build-time conversion from portable lat-long coordinates to RTX's dome basis."""
from hashlib import sha256
from pathlib import Path

import numpy as np
from unienv_sim.assets.cache_store import derived_file
from unienv_sim.scene import Choice
from unienv_sim.world.light_texture import linear_texture


def prepare_rtx_dome_textures(spec, sampled):
    """Bake possible non-uniform maps once; runtime light edits only use the paths."""
    if spec is None or spec.layout != "latlong" or spec.texture is None:
        return {}
    texture = spec.texture
    if isinstance(texture, Choice):
        weights = texture.p if texture.p is not None else (1,) * len(texture.options)
        sources = (source for source, weight in zip(texture.options, weights) if weight > 0)
    else:
        sources = (sampled.texture,) if sampled is not None else ()
    return {source: _rtx_latlong_texture(source) for source in dict.fromkeys(str(s) for s in sources if s is not None)}


def _rtx_latlong_texture(source):
    # The renderer reflects X with Y and Z unchanged. In longitude that is
    # phi -> pi - phi: reverse the columns and move the seam by half a turn.
    # No rotation is baked; the USD transform still handles world +Z yaw.
    try:
        import OpenEXR
    except ImportError as exc:
        raise ImportError("Isaac RTX lat-long lighting needs OpenEXR (install unienv-sim[hdr])") from exc

    source = Path(source).expanduser()
    digest = sha256(f"isaac-rtx-latlong-v1:{source.suffix.lower()}\0".encode())
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)

    def write(path):
        image = linear_texture(source)
        native = np.roll(image[:, ::-1], image.shape[1] // 2, axis=1)
        OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION}, {"RGB": native}).write(str(path))

    return str(derived_file("lighting", digest.hexdigest(), ".exr", write))
