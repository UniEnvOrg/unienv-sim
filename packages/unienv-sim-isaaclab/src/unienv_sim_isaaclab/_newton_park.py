"""Repin inactive Newton slot roots and batch passive rigid slot state."""

from itertools import groupby

import numpy as np
import torch
import warp as wp
from isaaclab_newton.assets.kernels import (
    get_link_vel_from_root_com_vel_func,
    get_link_velocity_in_com_frame_func,
)
from unienv_sim.state import fields as f

from ._identity import mjwarp_solver

Pose7 = wp.types.vector(length=7, dtype=wp.float32)


@wp.kernel
def _repin(parked: wp.array2d[wp.bool], pose: wp.array3d[float], origins: wp.array2d[float],
           roots: wp.array2d[wp.vec4i], q: wp.array[float], qd: wp.array[float],
           body_q: wp.array[wp.transform], body_qd: wp.array[wp.spatial_vector],
           warmstart: wp.array2d[float], linked: wp.array2d[int], fk: wp.array[wp.bool]):
    slot, row = wp.tid()
    if linked and linked[slot, row] >= 0:
        fk[linked[slot, row]] = parked[slot, row]
    if parked[slot, row]:
        root = roots[slot, row]
        start, velocity, body, column = root[0], root[1], root[2], root[3]
        xyz = wp.vec3()
        for j in range(3):
            xyz[j] = pose[slot, row, j] + origins[row, j]
            q[start + j] = xyz[j]
        rot = wp.quat(pose[slot, row, 4], pose[slot, row, 5], pose[slot, row, 6], pose[slot, row, 3])
        for j in range(4):
            q[start + 3 + j] = rot[j]
        for j in range(6):
            qd[velocity + j] = 0.0
            if column >= 0:
                warmstart[row, column + j] = 0.0
        body_q[body] = wp.transform(xyz, rot)
        body_qd[body] = wp.spatial_vector()


@wp.func
def _pose(q: wp.array[float], start: int):
    return wp.transform(wp.vec3(q[start], q[start + 1], q[start + 2]),
                        wp.quat(q[start + 3], q[start + 4], q[start + 5], q[start + 6]))


@wp.func
def _twist(qd: wp.array[float], start: int):
    return wp.spatial_vector(qd[start], qd[start + 1], qd[start + 2], qd[start + 3], qd[start + 4], qd[start + 5])


@wp.func
def _canonical(pose: wp.transform, origin: wp.vec3):
    xyz = wp.transform_get_translation(pose) - origin
    rot = wp.transform_get_rotation(pose)
    # Canonical wxyz in a 7-vector, not a Newton transform (xyzw).
    return Pose7(xyz[0], xyz[1], xyz[2], rot[3], rot[0], rot[1], rot[2])


@wp.struct
class _Slot:
    roots: wp.array2d[wp.vec4i]
    parked: wp.array2d[wp.bool]
    pose: wp.array2d[Pose7]
    parking: wp.array[Pose7]
    zero_acc: wp.array2d[wp.bool]
    saved_pose: wp.array2d[Pose7]
    saved_body: wp.array2d[Pose7]
    saved_twist: wp.array2d[wp.spatial_vector]


@wp.kernel
def _gather(choice: wp.array[int], slot: _Slot, origins: wp.array[wp.vec3],
            q: wp.array[float], qd: wp.array[float], com: wp.array[wp.vec3],
            poses: wp.array[Pose7], twists: wp.array[wp.spatial_vector], bodies: wp.array[Pose7]):
    row = wp.tid()
    i = choice[row]
    if i >= 0 and i < slot.roots.shape[0]:
        if slot.parked[i, row]:
            poses[row] = slot.saved_pose[i, row]
            bodies[row] = slot.saved_body[i, row]
            twists[row] = slot.saved_twist[i, row]
            return
        root = slot.roots[i, row]
        pose = _pose(q, root[0])
        poses[row] = _canonical(pose, origins[row])
        bodies[row] = poses[row]
        twists[row] = get_link_vel_from_root_com_vel_func(_twist(qd, root[1]), pose, com[root[2]])


@wp.kernel
def _scatter(rows: wp.array[wp.int64], choice: wp.array[int], slot: _Slot, origins: wp.array[wp.vec3],
             poses: wp.array[Pose7], twists: wp.array[wp.spatial_vector],
             q: wp.array[float], qd: wp.array[float], com: wp.array[wp.vec3],
             warmstart: wp.array2d[float], changed: wp.array[wp.bool]):
    i, j = wp.tid()
    row = int(rows[j])
    if i == 0:
        changed[row] = True
    root = slot.roots[i, row]
    was_parked = slot.parked[i, row]
    inactive = choice[row] != i
    slot.parked[i, row] = inactive
    if inactive and not was_parked:
        # Save exactly the pose and link twist that Binding.freeze would read.
        old = _pose(q, root[0])
        slot.saved_pose[i, row] = _canonical(old, origins[row])
        slot.saved_body[i, row] = slot.saved_pose[i, row]
        slot.saved_twist[i, row] = get_link_vel_from_root_com_vel_func(_twist(qd, root[1]), old, com[root[2]])

    if inactive or poses or was_parked:
        p = slot.parking[i]
        if not inactive:
            p = slot.saved_pose[i, row]
            if poses:
                p = poses[j]
        slot.pose[i, row] = p
        for d in range(3):
            q[root[0] + d] = p[d] + origins[row][d]
            q[root[0] + 3 + d] = p[d + 4]
        q[root[0] + 6] = p[3]

    # A pose-only patch leaves COM velocity alone, just like Lab's setter.
    if inactive or twists or was_parked:
        velocity = wp.spatial_vector()
        if not inactive:
            v = slot.saved_twist[i, row]
            if twists:
                v = twists[j]
            velocity = get_link_velocity_in_com_frame_func(v, _pose(q, root[0]), com[root[2]])
        for d in range(6):
            qd[root[1] + d] = velocity[d]
            if inactive and root[3] >= 0:
                warmstart[row, root[3] + d] = 0.0
        slot.zero_acc[i, row] = True


class RigidSlot:
    """One shared alias over passive rigid variants, indexed like the pin callback."""

    def __init__(self, world, name, members, roots, masks, poses, arts, warmstart):
        self.manager = world.native.backend_manager
        self.backend = self.manager.backend
        self.members = members
        self.warmstart = warmstart
        self.arts = wp.array(arts.T.copy(), dtype=int, device=world.device)
        self.changed = wp.zeros(world.batch_size, dtype=wp.bool, device=world.device)
        self.zero_acc = torch.zeros_like(masks)
        empty = wp.zeros_like(self.changed)
        self.pending = [(b, (empty, self.zero_acc[i, :, None, None])) for i, b in enumerate(members)]
        self.slot = _Slot()
        self.slot.roots = roots
        self.slot.parked = wp.from_torch(masks)
        self.slot.zero_acc = wp.from_torch(self.zero_acc)
        self.slot.pose = wp.from_torch(poses, dtype=Pose7)
        self.slot.parking = wp.array([world._parking_pose(name, i) for i in range(len(members))],
                                     dtype=Pose7, device=world.device)
        # As for the step graph, native checkpoints and the individual
        # bindings must keep using the same storage as the grouped kernels.
        pose = torch.stack([b.saved[f.ROOT_POSE] for b in members])
        twist = torch.stack([b.saved[f.ROOT_TWIST] for b in members])
        body = torch.stack([b.saved[f.BODY_POSE][:, 0] for b in members])
        self.slot.saved_pose = wp.from_torch(pose, dtype=Pose7)
        self.slot.saved_body = wp.from_torch(body, dtype=Pose7)
        self.slot.saved_twist = wp.from_torch(twist, dtype=wp.spatial_vector)
        for i, b in enumerate(members):
            b.saved[f.ROOT_POSE], b.saved[f.ROOT_TWIST] = pose[i], twist[i]
            b.saved[f.BODY_POSE] = body[i, :, None, :]
        self.choices = wp.from_torch(world._choices[name])
        self.origins = wp.from_torch(world._origins, dtype=wp.vec3)

    def read(self, alias):
        # Empty rows already contain the alias defaults. The selected free
        # joint is authoritative even between a pose write and the next FK.
        state = self.backend.state_0
        wp.launch(_gather, dim=self.choices.size, device=self.choices.device,
                  inputs=[self.choices, self.slot, self.origins, state.joint_q, state.joint_qd,
                          self.backend.model.body_com, wp.from_torch(alias[f.ROOT_POSE], dtype=Pose7),
                          wp.from_torch(alias[f.ROOT_TWIST], dtype=wp.spatial_vector),
                          wp.from_torch(alias[f.BODY_POSE][:, 0], dtype=Pose7)])

    def write(self, rows, patch):
        # Choice changes already have complete poses/twists from core. Here
        # a missing field normally means a partial write to a live choice.
        def packed(field, dtype):
            return wp.from_torch(patch[field].contiguous(), dtype=dtype) if field in patch else None

        if all(b.pending_slot is None for b in self.members):
            self.zero_acc.zero_()
        state = self.backend.state_0
        wp.launch(_scatter, dim=(len(self.members), len(rows)), device=self.choices.device,
                  inputs=[wp.from_torch(rows), self.choices, self.slot, self.origins,
                          packed(f.ROOT_POSE, Pose7), packed(f.ROOT_TWIST, wp.spatial_vector),
                          state.joint_q, state.joint_qd, self.backend.model.body_com, self.warmstart, self.changed])
        self.manager.invalidate_fk(env_mask=self.changed, articulation_ids=self.arts, consume_mask=True)
        for binding, pending in self.pending:
            binding.pending_slot = pending


def _groups(world, bindings, roots, masks, children, poses, arts, warmstart):
    # Bindings are contiguous in slot/choice order, excluding fixed bodies.
    first = 0
    for name, group in groupby(bindings, key=lambda b: b.slot_source[0]):
        members = list(group)
        last = first + len(members)
        if (name not in world.split_slots and len(members) == len(world.slot_specs[name].choices)
                and not children[first:last].any()
                and all(not (b.eager or b.targets or b.scene_base or b.pinned_base or b.joints)
                        and b.has_link_poses and len(b.ir.links) == 1 for b in members)):
            world._rigid_slots[name] = RigidSlot(
                world, name, members, roots[first:last], masks[first:last], poses[first:last], arts[first:last], warmstart)
        first = last


def bind_parking(world):
    """Share backing storage with state writes, mask changes and checkpoint restores."""
    import newton

    bindings = [world._rigids[key] for key, (slot, _) in world._slot_sources.items()
                if world.slot_modes[slot] == "park" and not world._rigids[key].fixed]
    if not bindings:
        return
    manager = world.native.backend_manager
    model = manager.backend.model
    poses = torch.stack([b.pose for b in bindings])
    masks = torch.stack([b.parked for b in bindings])
    for i, binding in enumerate(bindings):
        binding.pose, binding.parked = poses[i], masks[i]
    arts = np.stack([b.native.root_view.articulation_ids.numpy().reshape(world.batch_size) for b in bindings])
    starts = model.articulation_start.numpy()[arts]
    if not np.all(model.joint_type.numpy()[starts] == newton.JointType.FREE):
        raise ValueError("Newton park needs free roots for dynamic choices")
    q = model.joint_q_start.numpy()[starts]
    qd = model.joint_qd_start.numpy()[starts]
    body = model.joint_child.numpy()[starts]
    columns = np.full_like(qd, -1)
    warmstart = None
    solver = mjwarp_solver(world, required=False)
    if solver is not None:
        # Newton refreshes mjw_data.qpos/qvel on every solve, but not warm starts.
        warmstart = solver.mjw_data.qacc_warmstart
        mapping = solver.mjc_dof_to_newton_dof.numpy()
        reverse = np.full(model.joint_dof_count, -1, np.int32)
        rows, cols = np.nonzero(mapping >= 0)
        reverse[mapping[rows, cols]] = cols
        columns = reverse[qd]
    roots = wp.array(np.stack([q, qd, body, columns], axis=-1), dtype=wp.vec4i, device=world.device)
    inputs = [wp.from_torch(masks), wp.from_torch(poses), wp.from_torch(world._origins), roots]
    # A free rigid root is already in world coordinates. Only articulations
    # with descendants need an FK pass to carry the parked root to the links.
    children = model.articulation_end.numpy()[arts] > starts + 1
    _groups(world, bindings, roots, masks, children, poses, arts, warmstart)
    linked = fk = None
    if children.any():
        linked = wp.array(np.where(children, arts, -1), dtype=int, device=world.device)
        fk = wp.zeros(model.articulation_count, dtype=wp.bool, device=world.device)

    def repin(contacts, observables, state, dt):
        wp.launch(_repin, dim=roots.shape, device=model.device,
                  inputs=[*inputs, state.joint_q, state.joint_qd, state.body_q, state.body_qd, warmstart, linked, fk])
        if linked is not None:
            newton.eval_fk(model, state.joint_q, state.joint_qd, state, mask=fk)

    manager.register_post_solver_substep_callback(repin)
    return repin
