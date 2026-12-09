"""Opt-in policy diagnostics, using the same depth-aware overlay as UniEnv Sim cameras."""

from math import isfinite

from unienv_sim.scene.spec import CameraSpec, Intrinsics
from unienv_sim.viz.api import Viz
from unienv_sim.viz.overlay import composite


def draw_frames(rgb, depth, camera_pose, intrinsics, scale, batch_size, frames):
    """Composite world axes in the calibrated OpenCV view without changing the input.

    ``frames`` yields (batched XYZ/WXYZ pose, optional row mask, relative
    scale); the camera and images must be in the same row order. Scene depth
    is optical-axis metres, so axes behind the objects are occluded.
    """
    if rgb.ndim != 4 or rgb.shape[0] != batch_size or rgb.shape[-1] != 3:
        raise ValueError("Policy overlay needs RGB shaped (batch, height, width, 3)")
    if depth.shape != rgb.shape[:3] or camera_pose.shape != (batch_size, 7):
        raise ValueError("Policy overlay needs one depth image and one XYZ/WXYZ camera pose per row")
    if not isfinite(scale) or scale <= 0:
        raise ValueError("Policy overlay scale must be finite and positive")
    camera = CameraSpec("policy", (rgb.shape[2], rgb.shape[1]), Intrinsics(*intrinsics))
    viz = Viz(batch_size, camera_debug=True)
    for pose, mask, size in frames:
        viz.frame(pose, mask=mask, scale=scale * size)
    return composite(camera, camera_pose, rgb, depth, viz.primitives(), range(batch_size))
