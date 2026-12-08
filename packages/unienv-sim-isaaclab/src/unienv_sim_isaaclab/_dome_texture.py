"""Build-time conversion from portable lat-long coordinates to RTX's dome basis."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from unienv_sim.assets.cache_store import derived_file
from unienv_sim.world.light_texture import linear_texture


def prepare_rtx_dome_texture(dome):
    """Bake only the sampled map; a reload builds a new camera pass."""
    if dome is None or dome.texture is None or dome.layout != "latlong":
        return None
    # The renderer reflects X with Y and Z unchanged. In longitude that is
    # phi -> pi - phi: reverse the columns and move the seam by half a turn.
    # No rotation is baked; the USD transform still handles world +Z yaw.
    try:
        import OpenEXR
    except ImportError as exc:
        raise ImportError("Isaac RTX lat-long lighting needs OpenEXR (install unienv-sim[hdr])") from exc

    source = Path(dome.texture).expanduser()
    suffix = source.suffix.lower()
    snapshot = source.read_bytes()
    digest = sha256(f"isaac-rtx-latlong-v2:{suffix}\0".encode())
    digest.update(snapshot)

    def write(path):
        # The shared decoder (including OpenEXR) expects a filename. Decode
        # a private copy of the hashed bytes, never reopen the original path.
        with TemporaryDirectory(dir=path.parent) as directory:
            frozen = Path(directory) / f"source{suffix}"
            frozen.write_bytes(snapshot)
            image = linear_texture(frozen)
        native = np.roll(image[:, ::-1], image.shape[1] // 2, axis=1)
        OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION}, {"RGB": native}).write(str(path))

    return str(derived_file("lighting", digest.hexdigest(), ".exr", write))
