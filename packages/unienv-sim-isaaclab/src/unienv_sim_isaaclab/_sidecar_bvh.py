"""Refit the CPU sidecar's body trees after copying per-world inertia and geometry."""
import numpy as np
from scipy.spatial.transform import Rotation


class BodyBvh:
    """Shared topology only. Bounds live in each row's MjModel."""

    def __init__(self, m):
        # Child indices are relative to the body's tree, geom ids are absolute.
        # Restrict updates to body trees: mesh vertices and triangle trees are
        # shared by all worlds, even when geom_dataid selects another mesh.
        roots = np.repeat(m.body_bvhadr, m.body_bvhnum)
        starts = np.cumsum(m.body_bvhnum) - m.body_bvhnum
        nodes = roots + np.arange(len(roots)) - np.repeat(starts, m.body_bvhnum)
        leaves = m.bvh_nodeid[nodes] >= 0
        self.leaves = nodes[leaves]
        self.geoms = m.bvh_nodeid[self.leaves]
        self.bodies = m.geom_bodyid[self.geoms]
        parents = nodes[~leaves]
        children = roots[~leaves, None] + m.bvh_child[parents]
        depths = m.bvh_depth[parents]
        self.levels = []
        for depth in np.unique(depths)[::-1]:
            mask = depths == depth
            left, right = children[mask].T
            self.levels.append((parents[mask], left, right))

    def refit(self, m):
        if not self.leaves.size:
            return
        # MuJoCo's midphase transforms body trees by xipos/ximat, not
        # xpos/xmat. Newton can rotate principal axes even for fixed geoms.
        geoms, bodies = self.geoms, self.bodies
        inverse = Rotation.from_quat(m.body_iquat[bodies], scalar_first=True).as_matrix().transpose(0, 2, 1)
        rotation = inverse @ Rotation.from_quat(m.geom_quat[geoms], scalar_first=True).as_matrix()
        origin = m.geom_pos[geoms] - m.body_ipos[bodies]
        local = m.geom_aabb[geoms]  # mesh geom_size is Newton's scale, not its extent
        boxes = m.bvh_aabb
        boxes[self.leaves, :3] = (np.einsum('nij,nj->ni', inverse, origin)
                                  + np.einsum('nij,nj->ni', rotation, local[:, :3]))
        boxes[self.leaves, 3:] = np.einsum('nij,nj->ni', np.abs(rotation), local[:, 3:])
        for parents, left, right in self.levels:
            a, b = boxes[left], boxes[right]
            lo = np.minimum(a[:, :3] - a[:, 3:], b[:, :3] - b[:, 3:])
            hi = np.maximum(a[:, :3] + a[:, 3:], b[:, :3] + b[:, 3:])
            boxes[parents, :3] = .5 * (lo + hi)
            boxes[parents, 3:] = .5 * (hi - lo)
