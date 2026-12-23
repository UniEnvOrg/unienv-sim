"""Batched rigid transforms and tree kinematics in canonical link order."""

import sys

import numpy as np
from unienv_interface.backends import NumpyComputeBackend

from ..scene.spec import Pose
from .layout import joint_reference_position, joint_slices, joint_widths


def cross(a, b, backend):
    """Cross product of 3-vectors, broadcasting leading axes across ranks."""
    # Don't import torch for NumPy or JAX users.
    torch = sys.modules.get("torch")
    if (torch is not None and isinstance(a, torch.Tensor) and isinstance(b, torch.Tensor)
            and a.dtype == b.dtype and a.device == b.device and a.shape[-1:] == b.shape[-1:] == (3,)):
        return torch.linalg.cross(*torch.broadcast_tensors(a, b))
    ax, ay, az = a[..., 0], a[..., 1], a[..., 2]
    bx, by, bz = b[..., 0], b[..., 1], b[..., 2]
    return backend.stack((ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx), axis=-1)


def rotate(q, v, backend=None, *, cross_product=None):
    """Rotate 3-vectors by unit wxyz quaternions, broadcasting leading axes.

    Portable callers pass a ComputeBackend. An adapter with an optimized
    cross kernel can supply ``cross_product(a, b)`` instead, provided its
    leading-axis rules handle the supplied inputs.
    """
    u = q[..., 1:]
    if cross_product is not None:
        t = 2 * cross_product(u, v)
        return v + q[..., :1] * t + cross_product(u, t)
    t = 2 * cross(u, v, backend)
    return v + q[..., :1] * t + cross(u, t, backend)


def _quaternion_parts(a, b, backend):
    aw, au, bw, bu = a[..., :1], a[..., 1:], b[..., :1], b[..., 1:]
    w = aw * bw - backend.sum(au * bu, axis=-1, keepdims=True)
    u = aw * bu + bw * au + cross(au, bu, backend)
    return w, u


def quaternion_product(a, b, backend):
    """Hamilton product of wxyz quaternions, as an array with last dimension four."""
    return backend.concat(_quaternion_parts(a, b, backend), axis=-1)


def compose_pose(parent, local, backend=NumpyComputeBackend):
    """Compose position + unit wxyz-quaternion transforms, broadcasting leading axes."""
    a = parent[..., 3:]
    w, u = _quaternion_parts(a, local[..., 3:], backend)
    return backend.concat((parent[..., :3] + rotate(a, local[..., :3], backend), w, u), axis=-1)


def mounted_camera_pose(mount, local, state, *, asset_ir, body_poses, slots, split_slots,
                        backend=NumpyComputeBackend, device=None):
    """Resolve a mount against packed canonical state (the same rows as ``local``)."""
    from .fields import SLOT_CHOICE
    from .layout import slot_asset_key

    entity, name = mount
    bodies = body_poses(entity, state)

    def on_asset(ir):
        frame = next((item for item in ir.frames if item.name == name), None)
        link = name if frame is None else frame.link
        idx = next((i for i, item in enumerate(ir.links) if item.name == link), None)
        if idx is None:
            raise ValueError(f"No mount link or frame {name!r} in {entity!r}")
        parent = bodies[:, idx]
        if frame is not None:
            offset = backend.asarray((*frame.origin.position, *frame.origin.quat),
                                     dtype=parent.dtype, device=device)
            parent = compose_pose(parent, offset, backend)
        return compose_pose(parent, local, backend)

    if entity not in slots or entity in split_slots:
        return on_asset(asset_ir(entity))
    # Shared body layout does not imply identical named frame offsets.
    choices = state[entity][SLOT_CHOICE]
    slot = slots[entity]
    result = on_asset(asset_ir(slot_asset_key(entity, slot.choices[0].name)))
    for i, choice in enumerate(slot.choices[1:], 1):
        pose = on_asset(asset_ir(slot_asset_key(entity, choice.name)))
        result = backend.where((choices == i)[:, None], pose, result)
    return result


def relative_pose(parent, world, backend=NumpyComputeBackend):
    qi = backend.concat((parent[..., 3:4], -parent[..., 4:]), axis=-1)
    inv = backend.concat((rotate(qi, -parent[..., :3], backend), qi), axis=-1)
    return compose_pose(inv, world, backend)


def normalized_joint_axis(joint):
    """Normalize the authored joint axis, rejecting a nonfinite or zero length."""
    axis = np.asarray(joint.axis, dtype=float)
    norm = np.linalg.norm(axis)
    if not np.isfinite(norm) or norm == 0:
        raise ValueError(f"Invalid axis for joint {joint.name!r}")
    return axis / norm


def planar_axes(joint):
    """Return the reference-frame (x, y, normal) axes of a planar joint.

    Use the coordinate axis least aligned with the normal to construct x;
    ties use the first such coordinate axis, giving a stable right-handed basis.
    """
    normal = normalized_joint_axis(joint)
    x = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal))])
    x /= np.linalg.norm(x)
    return x, np.cross(normal, x), normal


def _motion_constants(joint, backend, dtype, device):
    def array(value):
        return backend.asarray(value, dtype=dtype, device=device)

    basis = None
    if joint.type in ("prismatic", "revolute", "continuous"):
        basis = array(normalized_joint_axis(joint))
    elif joint.type == "planar":
        basis = tuple(map(array, planar_axes(joint)))
    identity = array((1., 0., 0., 0.)) if joint.type == "prismatic" else None
    pivot = array(joint.pivot) if any(joint.pivot) and joint.type not in ("floating", "prismatic") else None
    return basis, identity, pivot


def _joint_motion(kind, reference, q, constants, backend, device):
    basis, identity, pivot = constants
    if kind == "floating":
        return q
    if kind == "prismatic":
        translation = (q - reference) * basis
        return backend.concat((translation, backend.broadcast_to(identity, (len(q), 4))), axis=-1)
    if kind == "planar":
        x, y, normal = basis
        translation = q[:, :1] * x + q[:, 1:2] * y
        half_angle = q[:, 2:3] * .5
        rotation = backend.concat((backend.cos(half_angle), normal * backend.sin(half_angle)), axis=-1)
    elif kind in ("revolute", "continuous"):
        half_angle = (q - reference) * .5
        translation = backend.zeros((len(q), 3), dtype=q.dtype, device=device)
        rotation = backend.concat((backend.cos(half_angle), basis * backend.sin(half_angle)), axis=-1)
    elif kind == "spherical":
        translation = backend.zeros((len(q), 3), dtype=q.dtype, device=device)
        rotation = q
    else:
        raise ValueError(f"Unknown movable joint type {kind!r}")
    if pivot is not None:
        translation = translation + pivot - rotate(rotation, pivot, backend)
    return backend.concat((translation, rotation), axis=-1)


def joint_motion(joint, q, backend, device):
    """Return packed (N, 7) origin-relative poses for the supplied movable joint coordinates."""
    return _joint_motion(joint.type, joint.default_position, q, _motion_constants(joint, backend, q.dtype, device),
                         backend, device)


def bind_body_poses(ir, names, *, backend, dtype, device):
    """Bind the requested FK paths and device constants for canonical state reads."""
    parents = {j.child: j.parent for j in ir.joints}
    needed = {ir.root}
    for name in names:
        while name not in needed:
            needed.add(name)
            name = parents[name]
    columns = {ir.root: 0}
    steps = []
    slices = joint_slices(ir)
    for joint in ir.joints:
        if joint.child not in needed:
            continue
        columns[joint.child] = len(steps) + 1
        origin = backend.asarray((*joint.origin.position, *joint.origin.quat), dtype=dtype, device=device)
        motion = None
        if joint.type != "fixed":
            start, width, _, _ = slices[joint.name]
            motion = (slice(start, start + width), joint.type, joint.default_position,
                      _motion_constants(joint, backend, dtype, device))
        steps.append((columns[joint.parent], origin, motion))
    selected = tuple(columns[name] for name in names)

    def read(root, q):
        poses = [root]
        for parent, origin, motion in steps:
            child = compose_pose(poses[parent], origin, backend)
            if motion is not None:
                index, kind, reference, constants = motion
                child = compose_pose(child, _joint_motion(kind, reference, q[:, index], constants, backend, device), backend)
            poses.append(child)
        return backend.stack(tuple(poses[i] for i in selected), axis=1)

    return read


def body_poses_from_joints(ir, root_pose, joint_pos, *, backend=NumpyComputeBackend, device=None):
    """Return (N, B, 7) link poses from (N, 7) roots and (N, nq) positions.

    The authored joint origin is the child pose at reference coordinates. Scalar
    motion uses ``position - default_position``; hinge, spherical and planar
    rotations are about the child-frame ``pivot``. Planar coordinates
    are ``(x, y, theta)`` in :func:`planar_axes`. Spherical positions are unit
    wxyz quaternions and floating positions are local translation followed by
    a unit wxyz quaternion (a free child transform, without a joint anchor).
    Geometry-local mesh reference poses are not link transforms. This walk
    uses the supplied positions, including mimic followers, without solving constraints.
    """
    root = backend.asarray(root_pose, device=device)
    if not backend.dtype_is_real_floating(root.dtype):
        root = backend.astype(root, backend.default_floating_dtype)
    if root.ndim != 2 or root.shape[1] != 7:
        raise ValueError("root_pose must have shape (N, 7)")
    slices = joint_slices(ir)
    nq = sum(q_len for _, q_len, _, _ in slices.values())
    if joint_pos is None and not nq:
        joint_pos = backend.zeros((len(root), 0), dtype=root.dtype, device=device)
    q = backend.asarray(joint_pos, dtype=root.dtype, device=device)
    if q.shape != (len(root), nq):
        raise ValueError(f"joint_pos must have shape ({len(root)}, {nq})")

    poses = {ir.root: root}
    for joint in ir.joints:
        origin = backend.asarray((*joint.origin.position, *joint.origin.quat), dtype=root.dtype, device=device)
        child = compose_pose(poses[joint.parent], origin, backend)
        if joint.type != "fixed":
            start, width, _, _ = slices[joint.name]
            child = compose_pose(child, joint_motion(joint, q[:, start:start + width], backend, device), backend)
        poses[joint.child] = child
    return backend.stack([poses[link.name] for link in ir.links], axis=1)


def _joint_coordinates(joint, value):
    if value is None:
        value = joint_reference_position(joint)
    if joint.type == "floating" and isinstance(value, Pose):
        value = (*value.position, *value.quat)
    q = np.atleast_1d(np.asarray(value, dtype=float))
    width, _ = joint_widths(joint.type)
    if q.shape != (width,):
        raise ValueError(f"Joint {joint.name!r} needs {width} generalized coordinates")
    return q


def _as_pose(row):
    return Pose(tuple(row[:3]), tuple(row[3:]))


def joint_motion_pose(joint, value=None):
    """Single joint's local motion relative to its origin, as a :class:`Pose`."""
    if joint.type == "fixed":
        return Pose()
    q = _joint_coordinates(joint, value)
    return _as_pose(joint_motion(joint, q[None], NumpyComputeBackend, None)[0])


def link_pose_map(ir, positions=None, root=Pose()):
    """Single-configuration adapter for exporters and IR parity checks.

    ``positions`` maps joint names to scalar values, coordinate vectors or
    floating-joint ``Pose`` objects. Missing joints use their reference coordinates.
    """
    positions = positions or {}
    coordinates = [_joint_coordinates(j, positions.get(j.name)) for j in ir.movable_joints]
    q = np.concatenate(coordinates)[None] if coordinates else None
    result = body_poses_from_joints(ir, [(*root.position, *root.quat)], q)
    return {link.name: _as_pose(row) for link, row in zip(ir.links, result[0])}
