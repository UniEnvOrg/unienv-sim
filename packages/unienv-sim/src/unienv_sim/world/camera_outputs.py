"""Canonical render-plane layout, independent of routing and rendering."""
from .segmentation import SEG_OUTPUTS

def camera_output_space(camera, output, backend):
    """Return the per-row image shape and compute dtype of a canonical output."""
    w, h = camera.resolution
    if output in {"rgb", "rgb_debug"}:
        return (h, w, 3), backend.uint8
    if output in {"normals", "position"}:
        return (h, w, 3), backend.float32
    if output in {"depth", "range"}:
        return (h, w), backend.float32
    if output in SEG_OUTPUTS:
        return (h, w), backend.int32
    raise ValueError(f"No array schema for camera output {output!r}")
