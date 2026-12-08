"""Opt-in policy diagnostics, using the same depth-aware overlay as UniEnv Sim cameras."""

from unienv_sim.scene.spec import CameraSpec, Intrinsics
from unienv_sim.viz.api import Viz
from unienv_sim.viz.overlay import composite


def draw_frames(rgb, depth, camera_pose, intrinsics, scale, batch_size, frames):
    camera = CameraSpec("policy", (rgb.shape[2], rgb.shape[1]), Intrinsics(*intrinsics))
    viz = Viz(batch_size, camera_debug=True)
    for pose, mask, size in frames:
        viz.frame(pose, mask=mask, scale=scale * size)
    return composite(camera, camera_pose, rgb, depth, viz.primitives(), range(batch_size))
