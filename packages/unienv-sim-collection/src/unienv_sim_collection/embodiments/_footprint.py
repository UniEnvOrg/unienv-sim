"""Build-time footprint of the robot's rigidly fixed base geometry."""
from math import atan2, hypot

import numpy as np

from unienv_sim.assets._kinematics import compose, rotation
from unienv_sim.assets.exporters._mesh import geometry
from unienv_sim.assets.exporters.primitives import Output
from unienv_sim.assets.ir import Plane
from unienv_sim.scene.spec import Pose

from ..scenes import Footprint


def footprint(ir, base):
    if not isinstance(base, Pose):
        raise ValueError("A footprint needs a concrete base pose, not a sampled pose")
    w, x, y, z = base.quat
    if x or y or not hypot(w, z):
        raise ValueError("A footprint needs an upright base pose")
    yaw = 2 * atan2(z, w)
    fixed = {ir.root: Pose()}
    for joint in ir.joints:
        if joint.type == "fixed" and joint.parent in fixed:
            fixed[joint.child] = compose(fixed[joint.parent], joint.origin)
    out = Output(ir, ".", role="physics", proxy=False, target=None)
    low, high = np.full(2, np.inf), np.full(2, -np.inf)
    for link in ir.links:
        if link.name not in fixed:
            continue
        for geom in link.collisions or link.visuals:
            if isinstance(geom.geometry, Plane):
                continue
            pose = compose(fixed[link.name], geom.origin)
            for mesh in geometry(out, geom.geometry):
                xy = (mesh.vertices @ rotation(pose.quat).T + pose.position)[:, :2]
                low, high = np.minimum(low, xy.min(axis=0)), np.maximum(high, xy.max(axis=0))
    if not np.isfinite(low).all():
        return Footprint(base.position[:2], (0., 0.), yaw)
    xy = (np.asarray(base.position) + rotation(base.quat) @ np.r_[(low + high) * .5, 0.])[:2]
    return Footprint(tuple(map(float, xy)), tuple(map(float, (high - low) * .5)), yaw)
