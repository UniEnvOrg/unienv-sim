"""Canonical entity state schemas derived from asset IRs."""

import numpy as np
from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata, proprio_metadata

from . import fields as f
from .layout import joint_slices, joint_units


def entity_state_space(ir, num_envs, *, backend=NumpyComputeBackend, device=None, dtype=None,
                       body_pose=False, body_twist=False, actuation=True, coupling_active=False):
    """Build the batched rigid/articulated state space for one asset IR.

    An IR of None builds just the root pose and twist (useful for a split slot alias).
    ``body_names`` identifies the penultimate link axis; UniEnv's ``names`` describes the last axis.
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
    if ir is None:
        return DictSpace(backend, spaces, device=device)
    if coupling_active and ir.couplings:
        spaces[f.COUPLING_ACTIVE] = BinarySpace(
            backend, shape=(num_envs, len(ir.couplings)), device=device,
            metadata=proprio_metadata(names=[c.follower for c in ir.couplings]))
    slices = joint_slices(ir)
    joints = {j.name: j for j in ir.movable_joints}
    if joints:
        q_units, v_units, low, high = [], [], [], []
        frames = {}
        rotations = {}
        for name, joint in joints.items():
            _, nq, _, _ = slices[name]
            q, v, _ = joint_units(joint.type)
            q_units.extend(q)
            v_units.extend(v)
            if nq == 1 and joint.limits is not None:
                low.append(joint.limits.lower)
                high.append(joint.limits.upper)
            else:
                low.extend([-np.inf] * nq)
                high.extend([np.inf] * nq)
            if joint.type == "spherical":
                frames[name] = "child"
                rotations[name] = "quat_wxyz"
            elif joint.type == "floating":
                frames[name] = ["parent"] * 3 + ["child"] * 3
                rotations[name] = "quat_wxyz"
            elif joint.type == "planar":
                frames[name] = "joint"
        semantic = dict(joint_names=list(joints), joint_slices=slices)
        spaces[f.JOINT_POS] = leaf((len(q_units),), low=low, high=high, units=q_units,
                                  joint_rotation=rotations or None, **semantic)
        spaces[f.JOINT_VEL] = leaf((len(v_units),), units=v_units, joint_frames=frames or None, **semantic)
    if actuation and ir.actuators:
        names = [a.name for a in ir.actuators]
        targets = [joint_units(joints[a.joint].type) for a in ir.actuators]
        semantic = dict(actuator_names=names, actuator_joints=[a.joint for a in ir.actuators],
                        actuator_kinds=[a.command_kind for a in ir.actuators], names=names)
        shape = (len(names),)
        spaces[f.ACTUATOR_TARGET_POS] = leaf(shape, units=[q[0] if len(q) == 1 else "1" for q, _, _ in targets], **semantic)
        spaces[f.ACTUATOR_TARGET_VEL] = leaf(shape, units=[v[0] if len(v) == 1 else "1" for _, v, _ in targets], **semantic)
        spaces[f.ACTUATOR_EFFORT] = leaf(shape, units=[effort for _, _, effort in targets], **semantic)
    names = [link.name for link in ir.links]
    if body_pose:
        spaces[f.BODY_POSE] = leaf((len(names), 7), body_names=names, optional=True, **pose)
    if body_twist:
        spaces[f.BODY_TWIST] = leaf((len(names), 6), body_names=names, optional=True, **twist)
    return DictSpace(backend, spaces, device=device)


def deformable_state_space(spec, rest, num_envs, *, backend=NumpyComputeBackend, device=None, dtype=None):
    """Canonical deformable L0 schema; particles retain the specified capacity."""
    dtype = backend.default_floating_dtype if dtype is None else dtype
    particles = spec.representation == "particles"
    shape = (num_envs, spec.max_particles if particles else len(rest.vertices), 3)
    names = (f.PARTICLE_POS, f.PARTICLE_VEL) if particles else (f.VERTEX_POS, f.VERTEX_VEL)
    leaves = {key: BoxSpace(backend, low=-np.inf, high=np.inf, shape=shape, dtype=dtype, device=device,
                            metadata=proprio_metadata(frame="world", names=["x", "y", "z"], units=[unit]*3))
              for key, unit in zip(names, ("m", "m/s"))}
    if particles:
        leaves[f.PARTICLE_ACTIVE] = BinarySpace(backend, shape=shape[:2], device=device)
    return DictSpace(backend, leaves, device=device, metadata=proprio_metadata(
        rest_geometry=rest.signature, representation=spec.representation, particle_kind=spec.particle_kind if particles else None))


def slot_choice_space(choices, num_envs, *, backend, device=None, dtype=None, semantic=True, allow_empty=False):
    """Packed integral choices in authored option order, with ``-1`` for an empty row when enabled."""
    choices = list(choices)
    detail = {"choices": choices, "empty_choice": -1} if allow_empty else {"choices": choices}
    info = metadata("slot_choice", **detail) if semantic else proprio_metadata(**detail)
    dtype = backend.int32 if dtype is None else dtype
    return BoxSpace(backend, low=-1 if allow_empty else 0, high=len(choices) - 1, shape=(num_envs,),
                    dtype=dtype, device=device, metadata=info)


def slot_active_space(num_envs, *, backend, device=None, semantic=True):
    """Schema for the packed active flag on a separately addressable variant."""
    if semantic:
        return BinarySpace(backend, (num_envs,), device=device, metadata=metadata("active"))
    return BinarySpace(backend, (num_envs,), device=device)
