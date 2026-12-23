"""Canonical coordinates and actuation for one cloned USD entity."""
import math
from typing import NamedTuple

import numpy as np
import torch

from unienv_sim.assets import AssetIR
from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices
from unienv_sim.state.kinematics import compose_pose, link_pose_map, relative_pose, rotate
from unienv_sim.world.index import EntityIndex

from ._drives import bound, drive_plan, native_pid_drives, native_tendon_drives, physx_drive_damping

TARGET = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


def xyzw(q):
    return torch.roll(q, -1, dims=-1)


def wxyz(q):
    return torch.roll(q, 1, dims=-1)


def rotation_vector(q):
    q = torch.where(q[..., :1] < 0, -q, q)
    v = q[..., 1:]
    s = v.norm(dim=-1, keepdim=True)
    angle = 2 * torch.atan2(s, q[..., :1])
    return v * torch.where(s > 1e-7, angle / s, 2)


def quaternion(v):
    angle = v.norm(dim=-1, keepdim=True)
    return torch.cat((torch.cos(angle / 2), (.5 * torch.sinc(angle / (2 * math.pi))) * v), dim=-1)


def command(a, value, joint, ctrl_range):
    if a.kind == "velocity":
        limit = bound(a.velocity_limit, getattr(joint.limits, "velocity", None))
        value = value.clamp(-limit, limit)
    ratio = a.gear * a.effort_gain if a.kind == "effort" else (a.control_scale / a.gear if a.gear else 0.)
    if ratio == 0:
        return torch.zeros_like(value)
    return (value / ratio).clamp(*ctrl_range) * ratio if ctrl_range is not None else value


class NativeEntry(NamedTuple):
    cfg: object
    ir: AssetIR
    fixed: bool
    poses: object
    joints: dict[str, str | tuple[str, ...]]
    bodies: dict[str, str]
    empty_frames: frozenset[str]
    pinned_base: bool = False
    frozen_fixed_base: bool = False


class Binding:
    def __init__(self, world, entry: NativeEntry, native, *, overrides=(), slot_source=None):
        _, authored, fixed, pose, joints, bodies, self.empty_frames, self.pinned_base, frozen_fixed_base = entry
        ir = authored.with_pinned_scene_base() if self.pinned_base else authored
        self.world, self.ir, self._native, self.fixed = world, ir, native, fixed
        self._pending_ticks = 0
        self.dirty = bool(ir.actuators)
        self.pose = world._array(pose).clone()
        self.targets = {key: world._zeros(world.batch_size, len(ir.actuators)) for key in TARGET.values()} if ir.actuators else {}
        self.scene_base = base = ir.scene_base_joint
        placement = authored.scene_base_joint
        self.root = placement.child if placement else ir.root
        self.anchored = authored.anchored_links if placement else frozenset()
        self.scene_origin = world._array((*placement.origin.position, *placement.origin.quat)) if placement else None
        names = tuple(j.name for j in ir.movable_joints)
        self.slices = joint_slices(ir)
        if base:
            start_q = start_v = 0
            self.body_to_joint = {}
            for name, (_, width_q, _, width_v) in self.slices.items():
                if name != base.name:
                    self.body_to_joint[name] = (start_q, width_q, start_v, width_v)
                    start_q, start_v = start_q + width_q, start_v + width_v
        else:
            self.body_to_joint = self.slices
        native_names = tuple(native.joint_names) if self.body_to_joint else ()
        self.joints = {}
        for name, (_, _, _, width) in self.body_to_joint.items():
            label = joints[name]
            labels = (label,) if isinstance(label, str) else label
            ids = tuple(i for part in labels for i, n in enumerate(native_names) if n == part or n.startswith(part + ":"))
            if len(ids) != width:
                raise NotImplementedError(f"Isaac Lab joint {name!r} needs {width} DOFs; {label!r} in {native_names!r}")
            self.joints[name] = ids
        dofs = tuple(i for ids in self.joints.values() for i in ids)
        self.dofs = world._ids_tensor(dofs)
        self.dof_read = slice(0, len(dofs)) if dofs == tuple(range(len(dofs))) else self.dofs
        body_names = tuple(b.name for b in ir.links)
        self.welded_static = not names and fixed and len(bodies) > 1 and not frozen_fixed_base
        order = tuple(native.body_names) if self.joints or frozen_fixed_base else (bodies[self.root],)
        ids = tuple(-1 if name in self.anchored else order.index(bodies[name]) for name in body_names)
        self.index = EntityIndex(names, body_names, tuple(self.joints[n][0] if n in self.joints else -1 for n in names), ids)
        # One device gather per articulation; not one launch per link. A
        # collapsed weld has no separate native poses for its children.
        physical = [i for i in ids if i >= 0]
        self.has_link_poses = len(set(physical)) == len(physical)
        if self.has_link_poses and len(ids) > 1:
            self._body_ids = world._ids_tensor(tuple(max(0, i) for i in ids))
            if self.anchored:
                scene_poses = link_pose_map(ir)
                columns = tuple(i for i, j in enumerate(ids) if j < 0)
                self._anchor_ids = world._ids_tensor(columns)
                self._anchor_local = world._array([(*p.position, *p.quat)
                                                   for p in (scene_poses[body_names[i]] for i in columns)])
        self.restitution_groups = None
        if world.uses_newton and not self.welded_static:
            groups = native.root_view.body_shapes
            if all(body >= 0 and len(groups[body]) for body in ids):
                self.restitution_groups = tuple(world._ids_tensor(tuple(groups[body])) for body in ids)
        self.massless_bodies = frozenset()
        self.material_groups = ()
        self.compliant_material = False
        if not self.welded_static:
            mass = native.data.body_mass.torch.reshape(world.batch_size, -1)
            self.massless_bodies = frozenset((mass <= 0).any(dim=0).nonzero().flatten().tolist())
        if world.uses_kit and not self.welded_static:
            import warp as wp

            view = native.root_view
            if hasattr(view, "link_paths"):
                counts = [world.native.physics_sim_view.create_rigid_body_view(path).max_shapes
                          for path in view.link_paths[0]]
                if sum(counts) != view.max_shapes:
                    raise ValueError("isaaclab: inconsistent PhysX collider topology")
                offsets = np.cumsum([0, *counts])
                self.material_groups = tuple(range(offsets[i], offsets[i + 1]) for i in ids)
            else:
                self.material_groups = (range(view.max_shapes),)
            if view.max_shapes:
                self.compliant_material = bool((wp.to_torch(view.get_material_properties())[..., 2] < 0).any())
        self.joint_specs = {j.name: j for j in ir.movable_joints}
        tendons = native_tendon_drives(ir) if world.uses_newton else {}
        pids = native_pid_drives(ir) if world.uses_newton else {}
        if pids:
            from newton.actuators import DrivePID

            group = native.actuators['native_pid']
            drives = group if isinstance(group, tuple) else (group,)
            if not drives or any(not isinstance(getattr(actuator, 'drive', None), DrivePID) for actuator in drives):
                raise ValueError(f"{world.backend_name}: PID group did not bind a native DrivePID")
        self.servo = drive_plan(ir, overrides, skip=tendons.keys() | pids.keys())
        self._tendon_commands = ()
        if tendons:
            from ._refusals import refuse
            from ._tendons import tendon_label

            labels = {t.name: tendon_label(i) for i, t in enumerate(ir.tendons)}
            names = tuple(native.fixed_tendon_names)
            for a in tendons.values():
                if names.count(labels.get(a.tendon)) != 1:
                    refuse(world.backend_name, "physics.isaac.tendon.unsupported", a.name,
                           f"{world.backend_name}: no unique native fixed tendon for {a.name!r}")
            self._tendon_commands = tuple((i, a, self.joint_specs[a.joint]) for i, a in tendons.items())
            self._tendon_ids = world._ids_tensor(tuple(names.index(labels[a.tendon]) for a in tendons.values()))
        self.drive_damped = physx_drive_damping(ir, self.servo, overrides) if not world.uses_newton else set()
        self.explicit = tuple((i, a, self.joints[a.joint][0], self.joint_specs[a.joint])
                              for i, a in enumerate(ir.actuators) if i not in tendons and i not in pids and a.joint not in self.servo)
        self.servos = tuple((i, a, self.joints[a.joint][0], self.joint_specs[a.joint])
                           for i, a in enumerate(ir.actuators) if i not in tendons and (i in pids or a.joint in self.servo))
        self._servo_groups = {}
        for kind in ("position", "velocity"):
            batch = tuple((i, a, dof, j) for i, a, dof, j in self.servos if a.command_kind == kind)
            if batch:
                self._servo_groups[kind] = batch, world._ids_tensor(tuple(dof for _, _, dof, _ in batch))
        if not world.uses_newton:
            springs = [(self.joints[j.name][0], j.springref) for j in ir.movable_joints if j.stiffness]
            if springs:
                # IsaacLab's existing command path writes the implicit drive
                # targets. Seed these unactuated columns once at binding.
                indices, rest = zip(*springs, strict=True)
                values = world._array(rest)[None].expand(world.batch_size, -1).contiguous()
                native.actuators.target_command.set_position_index(value=values, joint_ids=world._ids_tensor(indices))
        self._actuator_draws = {}
        # Explicit efforts depend on the current joint state. Other per-tick
        # readers (IMUs, clamped articulations) opt in when they bind.
        self.eager = bool(self.explicit)
        self.saved = None
        self.parked = None
        self.slot_source = slot_source
        self.park_write = None
        self.has_floating = any(nq == 7 for _, nq, _, _ in self.body_to_joint.values())
        self.scalar = all(nq == nv == 1 for _, nq, _, nv in self.body_to_joint.values())

    @property
    def native(self):
        # Lab's lazy velocities, COM poses, etc. key off the asset timestamp.
        # Catch up before *any* access, including state and property writes.
        self.flush()
        return self._native

    def flush(self):
        if self._pending_ticks:
            self._native.update(self._pending_ticks * self.world.world_timestep)
            self._pending_ticks = 0

    def advance(self, defer):
        self._pending_ticks += 1
        if not defer or self.eager:
            self.flush()

    def _native_positions(self, rows):
        q = self.native.data.joint_pos.torch
        return q[:, self.dof_read] if rows is self.world._all_rows else q[rows][:, self.dof_read]

    def positions(self, rows):
        q = self._native_positions(rows)
        if self.scalar:
            return q.clone() if rows is self.world._all_rows and isinstance(self.dof_read, slice) else q
        chunks = []
        for _, nq, v, nv in self.body_to_joint.values():
            native = q[:, v:v+nv]
            if nq == 4:
                native = quaternion(native)
            elif nq == 7:
                q_ball = quaternion(native[:, 3:])
                q_ball = torch.where(q_ball[:, :1] < 0., -q_ball, q_ball)
                native = torch.cat((native[:, :3], q_ball), dim=1)
            chunks.append(native)
        return torch.cat(chunks, dim=1)

    def _native_velocities(self, rows):
        velocity = self.native.data.joint_vel.torch
        return velocity[:, self.dof_read] if rows is self.world._all_rows else velocity[rows][:, self.dof_read]

    def _velocities(self, native_q, velocity, *, writing):
        chunks = []
        for _, nq, v, nv in self.body_to_joint.values():
            chunk = velocity[:, v:v+nv]
            if nq == 7:
                # Lab's ball velocity is in the parent anchor frame; the
                # portable floating-joint angular velocity is child-local.
                orientation = quaternion(native_q[:, v+3:v+6])
                if not writing:
                    orientation[:, 1:] *= -1
                omega = rotate(orientation, chunk[:, 3:], self.world.backend)
                chunk = torch.cat((chunk[:, :3], omega), dim=1)
            chunks.append(chunk)
        return torch.cat(chunks, dim=1)
    def _root_pose(self, selected):
        physical = self.native.data.root_link_pose_w.torch[selected]
        return torch.cat((physical[:, :3] - self.world._origins[selected], wxyz(physical[:, 3:])), dim=-1)

    def _base_reference(self, selected):
        return compose_pose(self.pose[selected], self.scene_origin, self.world.backend)

    def _base_position(self, selected):
        pose = relative_pose(self._base_reference(selected), self._root_pose(selected), self.world.backend)
        q = pose[:, 3:]
        return torch.cat((pose[:, :3], torch.where(q[:, :1] < 0., -q, q)), dim=1)

    def _base_velocity(self, selected):
        twist = self.native.data.root_link_vel_w.torch[selected]
        ref = self._base_reference(selected)[:, 3:]
        body = self._root_pose(selected)[:, 3:]
        inverse = lambda q: torch.cat((q[:, :1], -q[:, 1:]), dim=-1)
        return torch.cat((rotate(inverse(ref), twist[:, :3], self.world.backend),
                          rotate(inverse(body), twist[:, 3:], self.world.backend)), dim=-1)

    def link_poses(self, selected, root):
        """Owned canonical (world-local, wxyz) poses for the same rows as read()."""
        if len(self.index.body_names) == 1:
            return root[:, None, :].clone()
        # The public view resolves pending FK even immediately after state writes.
        raw = self.native.data.body_link_pose_w.torch[selected].index_select(1, self._body_ids)
        positions = raw[..., :3] - self.world._origins[selected, None, :]
        poses = torch.cat((positions, wxyz(raw[..., 3:])), dim=-1)
        if self.anchored:
            fixed = compose_pose(root[:, None, :], self._anchor_local, self.world.backend)
            poses.index_copy_(1, self._anchor_ids, fixed)
        return poses

    def refresh_parking(self):
        # Only membership edits and checkpoint restores need to pack the mask.
        # Dynamic bodies still need the same pose and zero twist after every tick.
        if self.fixed or self.parked is None:
            return
        rows = self.parked.nonzero().flatten()
        self.park_write = None
        if len(rows):
            pose = self.world.slot_parking_pose(*self.slot_source, len(rows))
            self.park_write = rows, {f.ROOT_POSE: pose, f.ROOT_TWIST: self.world._zeros(len(rows), 6)}

    def freeze(self, rows, pose):
        if self.saved is None:
            self.saved = self.read(self.world._rows(None))
            self.parked = torch.zeros(self.world.batch_size, dtype=torch.bool, device=self.world.device)
        fresh = rows[~self.parked[rows]]
        if len(fresh):
            for field, value in self.read(fresh).items():
                self.saved[field][fresh] = value
            self.parked.index_fill_(0, fresh, True)
            self.refresh_parking()
        self.write(rows, {f.ROOT_POSE: pose, f.ROOT_TWIST: self.world._zeros(len(rows), 6)})
        return fresh

    def thaw(self, rows):
        if self.parked is not None:
            rows = rows[self.parked[rows]]
            if len(rows):
                self.parked.index_fill_(0, rows, False)
                self.refresh_parking()
                self.write(rows, {field: value[rows] for field, value in self.saved.items()})

    def read(self, rows):
        full = rows is self.world._all_rows
        selected = slice(None) if full else rows
        pose = self.pose[selected].clone() if (self.scene_base or self.pinned_base) else self._root_pose(selected)
        velocity = self.world._zeros(len(rows), 6) if self.fixed else (
            self.native.data.root_link_vel_w.torch.clone() if full else self.native.data.root_link_vel_w.torch[rows])
        out = {f.ROOT_POSE: pose, f.ROOT_TWIST: velocity,
               **{k: a.clone() if full else a[rows] for k, a in self.targets.items()}}
        if self.joints:
            q = self.positions(rows)
            vel = self._native_velocities(rows)
            if full and isinstance(self.dof_read, slice):
                vel = vel.clone()
            if self.has_floating:
                vel = self._velocities(self._native_positions(rows), vel, writing=False)
            # Joint frames authored by the USD exporter align X to the IR axis. See _usd.py.
            out[f.JOINT_POS], out[f.JOINT_VEL] = q, vel
        if self.scene_base:
            qi, _, vi, _ = self.slices[self.ir.scene_base]
            q = out.get(f.JOINT_POS, self.world._zeros(len(rows), 0))
            v = out.get(f.JOINT_VEL, self.world._zeros(len(rows), 0))
            out[f.JOINT_POS] = torch.cat((q[:, :qi], self._base_position(selected), q[:, qi:]), dim=1)
            out[f.JOINT_VEL] = torch.cat((v[:, :vi], self._base_velocity(selected), v[:, vi:]), dim=1)
        if self.has_link_poses:
            out[f.BODY_POSE] = self.link_poses(selected, pose)
        if self.parked is not None:
            parked = self.parked[rows]
            for field, value in out.items():
                out[field] = torch.where(parked.reshape((len(rows),) + (1,) * (value.ndim-1)), self.saved[field][rows], value)
        return out

    def write(self, rows, patch):
        self.dirty = bool(self.targets)
        if self.scene_base:
            patch = self._write_scene_base(rows, patch)
        q = patch.get(f.JOINT_POS)
        vel = patch.get(f.JOINT_VEL)
        if q is not None and not self.scalar:
            chunks = []
            for start, nq, _, _ in self.body_to_joint.values():
                chunk = q[:, start:start+nq]
                if nq == 4:
                    chunk = rotation_vector(chunk)
                elif nq == 7:
                    chunk = torch.cat((chunk[:, :3], rotation_vector(chunk[:, 3:])), dim=1)
                chunks.append(chunk)
            q = torch.cat(chunks, dim=1)
        if self.has_floating and (q is not None or vel is not None):
            if vel is None:
                # Position-only state writes keep canonical twist, not the
                # old parent-frame ball velocity for the previous orientation.
                vel = self._velocities(self._native_positions(rows), self._native_velocities(rows), writing=False)
            vel = self._velocities(q if q is not None else self._native_positions(rows), vel, writing=True)
        if f.ROOT_POSE in patch:
            pose = patch[f.ROOT_POSE]
            self.pose[rows] = pose
            actor = self._base_reference(rows) if self.pinned_base else pose
            native = torch.cat((actor[:, :3] + self.world._origins[rows], xyzw(actor[:, 3:])), dim=1)
            self.native.write_root_link_pose_to_sim_index(root_pose=native.contiguous(), env_ids=rows)
        if not self.fixed and f.ROOT_TWIST in patch:
            self.native.write_root_link_velocity_to_sim_index(root_velocity=patch[f.ROOT_TWIST].contiguous(), env_ids=rows)
        if q is not None:
            self.native.write_joint_position_to_sim_index(position=q.contiguous(), joint_ids=self.dofs, env_ids=rows)
        if vel is not None:
            self.native.write_joint_velocity_to_sim_index(velocity=vel.contiguous(), joint_ids=self.dofs, env_ids=rows)
        for key in self.targets.keys() & patch.keys():
            self.targets[key][rows] = patch[key]
        if self.targets.keys() & patch.keys():
            self.update_targets(rows)

    def _write_scene_base(self, rows, patch):
        patch = dict(patch)
        entity = patch.pop(f.ROOT_POSE, None)
        if entity is not None and not torch.allclose(entity, self.pose[rows], atol=1e-7, rtol=0.):
            raise ValueError("Cannot teleport the anchored scenery of a loaded Isaac scene wrapper")
        qi, nq, vi, nv = self.slices[self.ir.scene_base]
        q = patch.pop(f.JOINT_POS, None)
        v = patch.pop(f.JOINT_VEL, None)
        if q is None and v is None:
            return patch
        ref = self._base_reference(rows)
        # A position-only edit preserves the portable (child-local) angular
        # velocity, not the native world-space twist at the old orientation.
        base_velocity = self._base_velocity(rows) if v is None else v[:, vi:vi+nv]
        if q is not None:
            pose = compose_pose(ref, q[:, qi:qi+nq], self.world.backend)
            native = torch.cat((pose[:, :3] + self.world._origins[rows], xyzw(pose[:, 3:])), dim=1)
            self.native.write_root_link_pose_to_sim_index(root_pose=native.contiguous(), env_ids=rows)
            if self.joints:
                patch[f.JOINT_POS] = torch.cat((q[:, :qi], q[:, qi+nq:]), dim=1)
        else:
            pose = self._root_pose(rows)
        twist = torch.cat((rotate(ref[:, 3:], base_velocity[:, :3], self.world.backend),
                           rotate(pose[:, 3:], base_velocity[:, 3:], self.world.backend)), dim=-1)
        self.native.write_root_link_velocity_to_sim_index(root_velocity=twist.contiguous(), env_ids=rows)
        if v is not None and self.joints:
            patch[f.JOINT_VEL] = torch.cat((v[:, :vi], v[:, vi+nv:]), dim=1)
        return patch

    def set_actuator_draw(self, name, field, rows, values):
        self.dirty = True
        entries = [(i, a, dof, j) for i, a, dof, j in (*self.servos, *self.explicit) if a.joint == name]
        for i, a, dof, j in entries:
            if field == "effort_limit" and name in self.servo:
                self.native.write_joint_effort_limit_to_sim_index(
                    limits=values.clamp_max(bound(getattr(j.limits, "effort", None)))[:, None],
                    joint_ids=self.world._ids_tensor((dof,)), env_ids=rows)
                continue
            key = (i, field)
            if key not in self._actuator_draws:
                default = getattr(a, field)
                if default is None:
                    default = (-float("inf"), float("inf")) if field == "ctrl_range" else float("inf")
                self._actuator_draws[key] = self.world._array(default).expand(self.world.batch_size, *values.shape[1:]).clone()
            self._actuator_draws[key][rows] = values

    def _ctrl_range(self, i, a, rows):
        bounds = self._actuator_draws.get((i, "ctrl_range"))
        return tuple(bounds[rows].unbind(-1)) if bounds is not None else a.ctrl_range

    def _effort_limit(self, i, a, j):
        draw = self._actuator_draws.get((i, "effort_limit"))
        cap = getattr(j.limits, "effort", None)
        return draw.clamp_max(bound(cap)) if draw is not None else bound(a.effort_limit, cap)

    def static_position_bounds(self, cache):
        """Batched command() is a single clamp only for unit-scale position servos."""
        if self.explicit or self._tendon_commands or self._servo_groups.keys() != {"position"}:
            return None
        batch, _ = self._servo_groups["position"]
        if len(batch) != cache.shape[1] or any(
                i != col or a.kind != "position" or a.ctrl_range is None or not a.gear or a.control_scale != a.gear
                for col, (i, a, _, _) in enumerate(batch)):
            return None
        return cache.new_tensor([a.ctrl_range for _, a, _, _ in batch]).unbind(-1)

    def update_position_ramp(self, cache, bounds):
        # Runtime parameter draws can appear after the first release.
        if bounds is None or self._actuator_draws:
            self.update_targets(self.world._all_rows)
            return
        _, dofs = self._servo_groups["position"]
        self.dirty = True
        self.native.actuators.target_command.set_position_index(
            value=cache.clamp(*bounds), joint_ids=dofs, env_ids=self.world._all_rows)

    def update_targets(self, rows):
        # Includes scheduled switches, masked writes and checkpoint restores.
        self.dirty = bool(self.targets)
        selected = slice(None) if rows is self.world._all_rows else rows
        for kind, (batch, dofs) in self._servo_groups.items():
            value = torch.stack([command(a, self.targets[TARGET[kind]][selected, i], j, self._ctrl_range(i, a, selected))
                                 for i, a, _, j in batch], -1)
            getattr(self.native.actuators.target_command, f"set_{kind}_index")(
                value=value, joint_ids=dofs, env_ids=rows)

        if self._tendon_commands:
            values = [command(a, self.targets[f.ACTUATOR_TARGET_POS][selected, i], j, self._ctrl_range(i, a, selected))
                      * (a.gear / a.control_scale) for i, a, j in self._tendon_commands]
            self.native.set_fixed_tendon_position_target_index(target=torch.stack(values, dim=-1),
                                                               fixed_tendon_ids=self._tendon_ids, env_ids=rows)

    def step(self):
        if self.explicit:
            q, v = self.native.data.joint_pos.torch, self.native.data.joint_vel.torch
            efforts = torch.zeros_like(v)
            for i, a, dof, j in self.explicit:
                u = command(a, self.targets[TARGET[a.kind]][:, i], j, self._ctrl_range(i, a, slice(None)))
                kp = self._actuator_draws.get((i, "kp"), a.kp)
                kd = self._actuator_draws.get((i, "kd"), a.kd)
                if a.kind == "position":
                    u = kp * (u - q[:, dof]) - kd * v[:, dof]
                elif a.kind == "velocity":
                    u = kd * (u - v[:, dof]) - kp * q[:, dof]
                limit = self._effort_limit(i, a, j)
                efforts[:, dof] += (u + a.effort_bias).clamp(-limit, limit)
            for _, _, dof, j in self.explicit:
                limit = bound(getattr(j.limits, "effort", None))
                efforts[:, dof].clamp_(-limit, limit)
            self.native.actuators.target_command.set_effort_index(value=efforts)
        self.native.write_data_to_sim()
        self.dirty = False
