"""One DirectGPU view per passive free-body slot, in choice-major order."""

import warnings

import numpy as np
import torch
import warp as wp
from isaaclab_ov.assets.kernels import (
    get_link_vel_from_root_com_vel_func,
    get_link_velocity_in_com_frame_func,
)
from isaaclab_ov.sim.views import OvPhysxView
from unienv_sim.state import fields as f
from unienv_sim.state.layout import slot_asset_key

Pose7 = wp.types.vector(length=7, dtype=wp.float32)


@wp.struct
class _Bodies:
    origins: wp.array[wp.vec3]
    choice: wp.array[int]
    parking: wp.array[Pose7]
    parked: wp.array2d[wp.bool]
    pose: wp.array2d[Pose7]
    saved: wp.array2d[Pose7]
    twist: wp.array2d[wp.spatial_vector]
    link: wp.array[wp.transform]
    velocity: wp.array[wp.spatial_vector]
    link_twist: wp.array[wp.spatial_vector]
    com: wp.array[wp.transform]


@wp.func
def _pose(b: _Bodies, idx: int, row: int):
    x = wp.transform_get_translation(b.link[idx]) - b.origins[row]
    q = wp.transform_get_rotation(b.link[idx])
    return Pose7(x[0], x[1], x[2], q[3], q[0], q[1], q[2])


@wp.kernel
def _convert(b: _Bodies):
    idx = wp.tid()
    b.link_twist[idx] = get_link_vel_from_root_com_vel_func(b.velocity[idx], b.link[idx], b.com[idx])


@wp.kernel
def _gather(b: _Bodies, poses: wp.array[Pose7], twists: wp.array[wp.spatial_vector]):
    row = wp.tid()
    i = b.choice[row]
    if i >= 0 and i < b.parked.shape[0]:
        idx = i * b.choice.shape[0] + row
        poses[row] = _pose(b, idx, row)
        twists[row] = b.link_twist[idx]


@wp.kernel
def _scatter(b: _Bodies, rows: wp.array[wp.int64], poses: wp.array[Pose7], twists: wp.array[wp.spatial_vector],
             move: wp.array[wp.bool], speed: wp.array[wp.bool], zero_acc: wp.array2d[wp.bool]):
    i, j = wp.tid()
    row = int(rows[j])
    idx = i * b.choice.shape[0] + row
    was_parked = b.parked[i, row]
    inactive = b.choice[row] != i
    if inactive and was_parked:
        return
    b.parked[i, row] = inactive
    if inactive:
        b.saved[i, row] = _pose(b, idx, row)
        b.twist[i, row] = b.link_twist[idx]
    if inactive or poses or was_parked:
        p = b.parking[i]
        if not inactive:
            p = b.saved[i, row]
            if poses:
                p = poses[j]
        b.pose[i, row] = p
        b.link[idx] = wp.transform(wp.vec3(p[0], p[1], p[2]) + b.origins[row], wp.quat(p[4], p[5], p[6], p[3]))
        move[idx] = True
    # A pose-only write on a live choice leaves the COM velocity untouched.
    if inactive or twists or was_parked:
        v = wp.spatial_vector()
        if not inactive:
            v = b.twist[i, row]
            if twists:
                v = twists[j]
        b.velocity[idx] = get_link_velocity_in_com_frame_func(v, b.link[idx], b.com[idx])
        b.link_twist[idx] = v
        speed[idx] = True
        zero_acc[i, row] = True
    elif poses:
        b.link_twist[idx] = get_link_vel_from_root_com_vel_func(b.velocity[idx], b.link[idx], b.com[idx])


class RigidSlot:
    def __init__(self, world, name, members):
        self.members = members
        paths = [p for member in members for p in member.native.root_view.prim_paths]
        self.view = OvPhysxView(world.native.backend_manager.get_physx_instance(), device=world.device, prim_paths=paths)
        self.gravity = self.view.binding_for("rigid_body_disable_gravity")
        if self.view.prim_paths != paths:
            self.view.close()
            raise RuntimeError(f"OvPhysX reordered rigid bodies for slot {name!r}")
        self.authored = np.empty(len(paths), dtype=np.uint8)
        self.gravity.read(self.authored)
        self.disabled = self.authored.copy()
        self.parked = torch.stack([b.parked for b in members])
        self.zero_acc = torch.zeros_like(self.parked)
        poses = torch.stack([b.pose for b in members])
        saved = torch.stack([b.saved[f.ROOT_POSE] for b in members])
        twist = torch.stack([b.saved[f.ROOT_TWIST] for b in members])
        for i, b in enumerate(members):
            b.parked, b.pose = self.parked[i], poses[i]
            b.saved[f.ROOT_POSE], b.saved[f.BODY_POSE], b.saved[f.ROOT_TWIST] = saved[i], saved[i, :, None], twist[i]
        self.bodies = b = _Bodies()
        b.origins = wp.from_torch(world._origins, dtype=wp.vec3)
        b.choice = wp.from_torch(world._choices[name])
        b.parking = wp.array([world._parking_pose(name, i) for i in range(len(members))], dtype=Pose7, device=world.device)
        b.parked = wp.from_torch(self.parked)
        b.pose = wp.from_torch(poses, dtype=Pose7)
        b.saved = wp.from_torch(saved, dtype=Pose7)
        b.twist = wp.from_torch(twist, dtype=wp.spatial_vector)
        self.move = wp.zeros(len(paths), dtype=wp.bool, device=world.device)
        self.speed = wp.zeros_like(self.move)
        b.link = wp.empty(len(paths), dtype=wp.transform, device=world.device)
        b.velocity = wp.empty(len(paths), dtype=wp.spatial_vector, device=world.device)
        b.link_twist = wp.empty_like(b.velocity)
        b.com = wp.empty_like(b.link)
        self.refresh_com()

    def refresh_com(self):
        # OvPhysX exposes the local COM as a CPU-only property.
        wp.copy(self.bodies.com, self.view.get_attribute("rigid_body_com_pose"))
        self.stale = True

    def _pull(self):
        # Like Lab, keep just-written poses and link twists until the next
        # step. Reading back through COM space would introduce roundoff.
        if not self.stale:
            return
        self.view.read_into("rigid_body_pose", self.bodies.link)
        self.view.read_into("rigid_body_velocity", self.bodies.velocity)
        wp.launch(_convert, self.move.size, device=self.move.device, inputs=[self.bodies])
        self.stale = False

    def read(self, alias):
        self._pull()
        wp.launch(_gather, self.bodies.choice.size, device=self.move.device,
                  inputs=[self.bodies, wp.from_torch(alias[f.ROOT_POSE], dtype=Pose7),
                          wp.from_torch(alias[f.ROOT_TWIST], dtype=wp.spatial_vector)])
        alias[f.BODY_POSE][:, 0].copy_(alias[f.ROOT_POSE])

    def write(self, rows, patch):
        def packed(field, dtype):
            return wp.from_torch(patch[field].contiguous(), dtype=dtype) if field in patch else None

        self._pull()
        self.move.zero_()
        self.speed.zero_()
        if all(b.pending_slot is None for b in self.members):
            self.zero_acc.zero_()
        wp.launch(_scatter, (len(self.members), len(rows)), device=self.move.device,
                  inputs=[self.bodies, wp.from_torch(rows), packed(f.ROOT_POSE, Pose7),
                          packed(f.ROOT_TWIST, wp.spatial_vector), self.move, self.speed, wp.from_torch(self.zero_acc)])
        self.view.set_attribute("rigid_body_pose", self.bodies.link, mask=self.move)
        self.view.set_attribute("rigid_body_velocity", self.bodies.velocity, mask=self.speed)
        # The property binding is CPU-only. Change flags once per switch, not
        # per actor or tick. Gravity is immutable through BodyProperties.
        disabled = self.authored | self.parked.flatten().cpu().numpy()
        changed = disabled ^ self.disabled
        if changed.any():
            self.gravity.write(disabled, mask=changed)
            self.disabled = disabled
        for i, binding in enumerate(self.members):
            binding.pending_slot = self, self.zero_acc[i, :, None, None]

    def refresh_asset(self, native, i):
        # invalidate_state_mask invalidates only derived data, not the root
        # buffers. Restore those too if the user asks before the next step.
        rows = slice(i * self.parked.shape[1], (i + 1) * self.parked.shape[1])
        data = native.data
        data.root_link_pose_w.torch.copy_(wp.to_torch(self.bodies.link)[rows])
        data.root_com_vel_w.torch.copy_(wp.to_torch(self.bodies.velocity)[rows])
        native.invalidate_state_mask()
        data.root_link_vel_w.torch.copy_(wp.to_torch(self.bodies.link_twist)[rows])

    def check(self, name):
        actual = wp.to_torch(self.view.get_attribute("rigid_body_pose")).view(*self.parked.shape, 7)
        expected = wp.to_torch(self.bodies.parking)[:, None, :3] + wp.to_torch(self.bodies.origins)
        moved = (actual[..., :3] != expected).any(-1) | (actual[..., 3:6].abs() > 1.e-6).any(-1)
        if (moved & self.parked).any():
            warnings.warn(f"OvPhysX: a parked choice in slot {name!r} moved while inactive", RuntimeWarning, stacklevel=3)
            return False
        return True

    def release(self):
        # A retained native handle can issue wrenches. Restore the original
        # flags and resume the individual per-tick repins before exposing it.
        self.gravity.write(self.authored, mask=self.disabled ^ self.authored)
        for member in self.members:
            member.flush()
            member.refresh_parking()
        self.view.close()


def bind_parking(world):
    if world.native_inputs.bindings or any(d.attachments for d in world.scene.deformables):
        return
    for name, slot in world.slot_specs.items():
        if world.slot_modes[name] != "park" or name in world.split_slots:
            continue
        members = [world._rigids[slot_asset_key(name, obj.name)] for obj in slot.choices]
        if all(not (b.fixed or b.eager or b.targets or b.scene_base or b.pinned_base or b.joints)
               and b.has_link_poses and len(b.ir.links) == 1 for b in members):
            world._rigid_slots[name] = RigidSlot(world, name, members)
