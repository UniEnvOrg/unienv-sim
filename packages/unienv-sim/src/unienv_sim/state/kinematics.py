"""Batched rigid transforms and tree kinematics in canonical link order."""

import numpy as np

from unienv_interface.backends import NumpyComputeBackend

from .layout import joint_slices


def _cross(a, b, xp):
    # Unlike some backends' cross product, this broadcasts operands of different ranks.
    ax, ay, az = a[..., 0], a[..., 1], a[..., 2]
    bx, by, bz = b[..., 0], b[..., 1], b[..., 2]
    return xp.stack((ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx), axis=-1)


def _rotate(q, v, xp):
    u = q[..., 1:]
    t = 2 * _cross(u, v, xp)
    return v + q[..., :1] * t + _cross(u, t, xp)


def compose_pose(parent, local, xp=NumpyComputeBackend):
    """Compose position + unit wxyz-quaternion transforms, broadcasting leading axes."""
    a, b = parent[..., 3:], local[..., 3:]
    aw, au, bw, bu = a[..., :1], a[..., 1:], b[..., :1], b[..., 1:]
    w = aw * bw - xp.sum(au * bu, axis=-1, keepdims=True)
    u = aw * bu + bw * au + _cross(au, bu, xp)
    return xp.concat((parent[..., :3] + _rotate(a, local[..., :3], xp), w, u), axis=-1)


def relative_pose(parent, world, xp=NumpyComputeBackend):
    qi = xp.concat((parent[..., 3:4], -parent[..., 4:]), axis=-1)
    inv = xp.concat((_rotate(qi, -parent[..., :3], xp), qi), axis=-1)
    return compose_pose(inv, world, xp)


def body_poses_from_joints(ir, root_pose, joint_pos, *, backend=NumpyComputeBackend, device=None):
    """Return (N, B, 7) link poses from (N, 7) roots and (N, nq) positions.

    Spherical positions are unit wxyz quaternions; floating positions are local
    translation followed by a unit wxyz quaternion. Recorded positions (including
    mimic followers) are authoritative. This walk does not solve loop constraints.
    """
    xp = backend
    root = xp.asarray(root_pose, device=device)
    if not xp.dtype_is_real_floating(root.dtype):
        root = xp.astype(root, xp.default_floating_dtype)
    if root.ndim != 2 or root.shape[1] != 7:
        raise ValueError("root_pose must have shape (N, 7)")
    slices = joint_slices(ir)
    nq = sum(q_len for _, q_len, _, _ in slices.values())
    if joint_pos is None and not nq:
        joint_pos = xp.zeros((len(root), 0), dtype=root.dtype, device=device)
    q = xp.asarray(joint_pos, dtype=root.dtype, device=device)
    if q.shape != (len(root), nq):
        raise ValueError(f"joint_pos must have shape ({len(root)}, {nq})")

    poses = {ir.root: root}
    for joint in ir.joints:
        origin = xp.asarray((*joint.origin.position, *joint.origin.quat), dtype=root.dtype, device=device)
        child = compose_pose(poses[joint.parent], origin, xp)
        if joint.type == "floating":
            start, width, _, _ = slices[joint.name]
            child = compose_pose(child, q[:, start:start + width], xp)
        elif joint.type == "spherical":
            start, width, _, _ = slices[joint.name]
            motion = xp.concat((xp.zeros_like(child[:, :3]), q[:, start:start + width]), axis=-1)
            child = compose_pose(child, motion, xp)
        elif joint.type != "fixed":
            axis = np.asarray(joint.axis, dtype=float)
            norm = np.linalg.norm(axis)
            if not np.isfinite(norm) or norm == 0:
                raise ValueError(f"Invalid axis for joint {joint.name!r}")
            axis = xp.asarray(axis / norm, dtype=root.dtype, device=device)
            start = slices[joint.name][0]
            x = q[:, start:start + 1]
            if joint.type == "prismatic":
                child = xp.concat((child[:, :3] + _rotate(child[:, 3:], axis * x, xp), child[:, 3:]), axis=-1)
            elif joint.type in {"revolute", "continuous"}:
                h = x * 0.5
                motion = xp.concat((xp.zeros_like(child[:, :3]), xp.cos(h), axis * xp.sin(h)), axis=-1)
                child = compose_pose(child, motion, xp)
            else:
                raise ValueError(f"Unknown joint type {joint.type!r} for {joint.name!r}")
        poses[joint.child] = child
    return xp.stack([poses[link.name] for link in ir.links], axis=1)
