"""Shared native pinhole capture for raster and Madrona."""

import numpy as np
import torch

from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.lighting import direction
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._adapter import CameraAdapter


def _light_dict(light):
    return dict(type="directional" if isinstance(light, DistantLight) else
                "spot" if isinstance(light, SpotLight) else "point", pos=tuple(light.pose.position),
                dir=tuple(direction(light.pose)), color=light.color,
                intensity=light.illuminance if isinstance(light, DistantLight) else light.power,
                shadow=light.cast_shadows)


def _clear_depth(near, far):
    # Match the pinned native float32 depth-buffer linearization exactly.
    # Do not simplify to far: rounding can shift the miss sentinel.
    near32, far32 = np.float32(near), np.float32(far)
    return np.float32(2.) * (near32 * far32) / (far32 + near32 - (far32 - near32))


def _geometric_normals(depth, rays):
    """Normals of the visible triangles, from one-sided optical-depth derivatives.

    Native normal passes shade interpolated vertex normals and quantize to
    RGB8. They disagree with the geometric surface even inside a cube face.
    Pick the nearer same-surface neighbor independently on each axis; do not
    cross a background or depth discontinuity at a silhouette.
    """
    h, w = depth.shape[-2:]
    if min(h, w) < 2:
        return torch.full((*depth.shape, 3), torch.nan, dtype=depth.dtype, device=depth.device)
    valid = torch.isfinite(depth)
    points = rays * depth.masked_fill(~valid, 0.)[..., None]

    def tangent(dim):
        prev, nex = depth.roll(1, dim), depth.roll(-1, dim)
        left, right = valid.roll(1, dim), valid.roll(-1, dim)
        left.select(dim, 0).fill_(False)
        right.select(dim, -1).fill_(False)
        # Exclude neighbors across a substantial jump; otherwise choose the
        # smaller depth difference to reduce mixing across triangle edges.
        tol = .08 * depth
        dp, dn = (prev - depth).abs(), (nex - depth).abs()
        left, right = left & (dp <= tol), right & (dn <= tol)
        use_right = right & (~left | (dn <= dp))
        pdim = dim - 1
        vec = torch.where(use_right[..., None], points.roll(-1, pdim) - points, points - points.roll(1, pdim))
        return vec, left | right

    dx, vx = tangent(-1)
    dy, vy = tangent(-2)
    n = torch.linalg.cross(dy, dx)
    length = torch.linalg.vector_norm(n, dim=-1)
    n = n / length.clamp_min(torch.finfo(depth.dtype).tiny)[..., None]
    return n.masked_fill(~(valid & vx & vy & (length > 0))[..., None], torch.nan)


class Pinhole(CameraAdapter):
    def __init__(self, cameras, scene, sample):
        super().__init__(cameras, scene, sample)
        self.uploaded_poses = set()

    def invalidate_pose(self, name):
        self.uploaded_poses.discard(name)

    def pose_targets(self, name):
        yield self.native[name]

    def upload(self, group, rows):
        cameras = self.cameras
        for name, _ in group:
            static = cameras.cameras[name].mount is None
            if static and name in self.uploaded_poses:
                continue
            # A sparse first draw can still cause the native renderer to draw every row.
            upload_rows = cameras.world._rows(None) if static else rows
            transform = cameras.transform(name, upload_rows).cpu().numpy()
            indices = None if upload_rows is cameras.world._rows(None) else rows.cpu().numpy()
            for camera in self.pose_targets(name):
                camera.set_pose(transform=transform, envs_idx=indices)
            if static:
                self.uploaded_poses.add(name)

    def capture(self, name, want, passes, seg, level, rows, data, *, force, mixed=False, host_rows=None, camera=None):
        cameras = self.cameras
        with cameras.segmentation.use(self.name, level):
            camera = self.native[name] if camera is None else camera
            # Invalidate the native frame cache once per capture group, not
            # between cameras sharing a Madrona draw or split raster passes.
            if force:
                cameras.world.native.visualizer.sync()
            rgb, depth, ids, _ = camera.render(rgb="rgb" in passes, depth=bool({"depth", "normals"} & passes),
                                              segmentation=bool(passes & SEG_OUTPUTS))
        for key, image in (("rgb", rgb), ("depth", depth), (seg, ids)):
            if key in want:
                data[key] = cameras.pack(name, key, self.name, image, rows, host_rows=host_rows, mixed=mixed)
        if "normals" in want:
            packed = data.get("depth")
            if packed is None:
                packed = cameras.pack(name, "depth", self.name, depth, rows, host_rows=host_rows)
            data["normals"] = _geometric_normals(packed, cameras.normal_rays[name, self.name])
