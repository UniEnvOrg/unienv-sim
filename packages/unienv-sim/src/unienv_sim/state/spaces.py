"""Canonical entity state schemas derived from asset IRs."""

import numpy as np

from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata

from . import fields as f


def entity_state_space(ir, num_envs, *, backend=NumpyComputeBackend, device=None, dtype=None,
                       body_pose=False, body_twist=False, actuation=True):
    """Build the batched rigid/articulated state space for one asset IR.

    Joint arrays use scalar movable joints in canonical order. ``body_names``
    identifies the penultimate (link) axis; UniEnv's ``names`` describes the last axis.
    """
    dtype = backend.default_floating_dtype if dtype is None else dtype

    def leaf(shape, *, low=-np.inf, high=np.inf, **semantic):
        if isinstance(low, list):
            low = backend.asarray(low, dtype=dtype, device=device)
            high = backend.asarray(high, dtype=dtype, device=device)
        return BoxSpace(backend, low=low, high=high, shape=(num_envs, *shape),
                        dtype=dtype, device=device, metadata=proprio_metadata(**semantic))

    pose = dict(frame="world", rotation="quat_wxyz", units=["m"] * 3 + ["1"] * 4)
    twist = dict(frame="world", units=["m/s"] * 3 + ["rad/s"] * 3)
    spaces = {f.ROOT_POSE: leaf((7,), **pose), f.ROOT_TWIST: leaf((6,), **twist)}
    joints = ir.movable_joints
    if joints:
        for joint in joints:
            if joint.type not in {"prismatic", "revolute", "continuous"}:
                raise ValueError(f"The scalar joint state contract cannot represent {joint.type} joint {joint.name!r}")
        names = [j.name for j in joints]
        units = ["m" if j.type == "prismatic" else "rad" for j in joints]
        velocity = [unit + "/s" for unit in units]
        effort = ["N" if unit == "m" else "N*m" for unit in units]
        low = [j.limits.lower if j.limits else -np.inf for j in joints]
        high = [j.limits.upper if j.limits else np.inf for j in joints]
        shape = (len(joints),)
        spaces[f.JOINT_POS] = leaf(shape, low=low, high=high, names=names, units=units)
        spaces[f.JOINT_VEL] = leaf(shape, names=names, units=velocity)
        if actuation:
            spaces[f.JOINT_TARGET_POS] = leaf(shape, low=low, high=high, names=names, units=units)
            spaces[f.JOINT_TARGET_VEL] = leaf(shape, names=names, units=velocity)
            spaces[f.JOINT_EFFORT] = leaf(shape, names=names, units=effort)
    names = [link.name for link in ir.links]
    if body_pose:
        spaces[f.BODY_POSE] = leaf((len(names), 7), body_names=names, optional=True, **pose)
    if body_twist:
        spaces[f.BODY_TWIST] = leaf((len(names), 6), body_names=names, optional=True, **twist)
    return DictSpace(backend, spaces, device=device)
