"""Build-time conversion from portable lat-long coordinates to RTX's dome basis."""
import numpy as np
from unienv_sim.world.light_texture import texture_artifact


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

    def write(path, image):
        native = np.roll(image[:, ::-1], image.shape[1] // 2, axis=1)
        OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION}, {"RGB": native}).write(str(path))

    return str(texture_artifact(dome.texture, dome.layout, recipe="isaac-rtx-latlong-v3", suffix=".exr", write=write))
