"""The scalar tree that affects the requested TCPs, shared by the portable solvers."""

from dataclasses import replace

import numpy as np

from ..assets.ir import AssetIR, Frame, JointLimits, Link, SCALAR_JOINT_TYPES
from ..state.kinematics import normalized_joint_axis
from ..state.layout import joint_reference_position, joint_slices

IDENTITY = (0., 0., 0., 1., 0., 0., 0.)


def link_paths(ir, links):
    """Return the ancestor joints, link names and local transforms, in the requested link order."""
    parents = {j.child: j for j in ir.joints}
    frames = {f.name: f for f in ir.frames}
    bodies = {link.name for link in ir.links}
    if not links or len({(isinstance(link, Frame), link.name if isinstance(link, Frame) else link)
                         for link in links}) != len(links):
        raise ValueError("IK needs distinct target links")
    names, offsets, ancestors = [], [], set()
    for name in links:
        if isinstance(name, Frame):
            body, offset = name.link, (*name.origin.position, *name.origin.quat)
            if body not in bodies:
                raise ValueError(f"IK frame {name.name!r} names missing link {body!r}")
        elif name in bodies:
            body, offset = name, IDENTITY
        elif name in frames:
            frame = frames[name]
            body, offset = frame.link, (*frame.origin.position, *frame.origin.quat)
        else:
            raise ValueError(f"Unknown IK link/frame {name!r}")
        names.append(body)
        offsets.append(offset)
        while body != ir.root:
            j = parents[body]
            ancestors.add(j.name)
            body = j.parent
    return ancestors, names, offsets


def position_limits(ir, joints):
    """Intersect physical joint bounds with all position actuator control ranges."""
    physical = {j.name: j.limits for j in ir.movable_joints}
    result = {}
    for name in joints:
        lim = physical[name] or JointLimits(-np.inf, np.inf)
        lo, hi = lim.lower, lim.upper
        for a in ir.actuators:
            if a.joint == name and a.kind == "position" and a.ctrl_range is not None:
                lo, hi = max(lo, a.ctrl_range[0]), min(hi, a.ctrl_range[1])
        if lo > hi:
            raise ValueError(f"Conflicting position limits on joint {name!r}")
        result[name] = replace(lim, lower=lo, upper=hi)
    return result


class IKModel:
    def __init__(self, ir, links, joints):
        ancestors, bodies, offsets = link_paths(ir, links)
        chain = tuple(j for j in ir.joints if j.name in ancestors)
        moving = {j.name for j in chain if j.type != "fixed"}
        scalar = {j.name for j in chain if j.type in SCALAR_JOINT_TYPES}
        if not joints or len(set(joints)) != len(joints) or not set(joints) <= scalar:
            raise ValueError("IK joints must be distinct scalar movable ancestors of the target links")
        if any(c.follower in moving or c.leader in joints for c in ir.couplings):
            raise ValueError("Portable IK does not enforce joint couplings on controlled paths")
        for loop in ir.loop_closures:
            a, _, _ = link_paths(ir, (loop.link_a,))
            b, _, _ = link_paths(ir, (loop.link_b,))
            if moving & (a ^ b):
                raise ValueError(f"Portable IK does not enforce loop closure {loop.name!r} on a target path")
        joint_limits = position_limits(ir, joints)
        chain = tuple(replace(j, axis=tuple(normalized_joint_axis(j)), limits=joint_limits.get(j.name, j.limits))
                      if j.type in SCALAR_JOINT_TYPES else j for j in chain)
        self.ir = AssetIR(ir.name, ir.root, (Link(ir.root), *(Link(j.child) for j in chain)), chain)
        self.bodies, self.offsets = bodies, np.asarray(offsets)
        slices = joint_slices(ir)
        self.slices = joint_slices(self.ir)
        self.full_ids = [i for j in self.ir.movable_joints for i in range(slices[j.name][0], sum(slices[j.name][:2]))]
        self.full_width = sum(s[1] for s in slices.values())
        self.selected = [self.slices[name][0] for name in joints]
        self.default = np.array([v for j in self.ir.movable_joints for v in joint_reference_position(j)])
        self.lo, self.hi = [np.array([getattr(joint_limits[j], bound) for j in joints])
                            for bound in ("lower", "upper")]
