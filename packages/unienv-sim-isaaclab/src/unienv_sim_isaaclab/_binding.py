"""Canonical coordinates and actuation for one cloned USD entity."""
import math
from typing import NamedTuple

import numpy as np
import torch

from unienv_sim.assets import AssetIR
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import rotate
from unienv_sim.state.layout import joint_slices
from unienv_sim.world.index import EntityIndex

from ._drives import bound, drive_plan, native_tendon_drives, physx_drive_damping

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


class Binding:
    def __init__(self, world, entry: NativeEntry, native, *, overrides=()):
        _, ir, fixed, pose, joints, bodies, self.empty_frames = entry
        self.world, self.ir, self.native, self.fixed = world, ir, native, fixed
        self.pose = world._array(pose).clone()
        self.targets = {key: world._zeros(world.batch_size, len(ir.actuators)) for key in TARGET.values()} if ir.actuators else {}
        names = tuple(j.name for j in ir.movable_joints)
        self.slices = joint_slices(ir)
        native_names = tuple(native.joint_names) if names else ()
        self.joints = {}
        for name, (_, _, _, width) in self.slices.items():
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
        self.welded_static = not names and fixed and len(bodies) > 1
        order = tuple(native.body_names) if names else (bodies[ir.root],)
        ids = tuple(order.index(bodies[name]) for name in body_names)
        self.index = EntityIndex(names, body_names, tuple(self.joints[n][0] for n in names), ids)
        self.restitution_groups = None
        if world.uses_newton and not self.welded_static:
            groups = native.root_view.body_shapes
            if all(len(groups[body]) for body in ids):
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
        self.servo = drive_plan(ir, overrides, skip=tendons)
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
                              for i, a in enumerate(ir.actuators) if i not in tendons and a.joint not in self.servo)
        self.servos = tuple((i, a, self.joints[a.joint][0], self.joint_specs[a.joint])
                           for i, a in enumerate(ir.actuators) if i not in tendons and a.joint in self.servo)
        self._servo_groups = {}
        for kind in ("position", "velocity"):
            batch = tuple((i, a, dof, j) for i, a, dof, j in self.servos if a.kind == kind)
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
        self.saved = None
        self.parked = None
        self.has_floating = any(nq == 7 for _, nq, _, _ in self.slices.values())
        self.scalar = all(nq == nv == 1 for _, nq, _, nv in self.slices.values())

    def _native_positions(self, rows):
        q = self.native.data.joint_pos.torch
        return q[:, self.dof_read] if rows is self.world._all_rows else q[rows][:, self.dof_read]

    def positions(self, rows):
        q = self._native_positions(rows)
        if self.scalar:
            return q.clone() if rows is self.world._all_rows and isinstance(self.dof_read, slice) else q
        chunks = []
        for _, nq, v, nv in self.slices.values():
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
        for _, nq, v, nv in self.slices.values():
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

    def freeze(self, rows, pose):
        if not len(rows):
            return
        if self.saved is None:
            self.saved = self.read(self.world._rows(None))
            self.parked = torch.zeros(self.world.batch_size, dtype=torch.bool, device=self.world.device)
        fresh = rows[~self.parked[rows]]
        if len(fresh):
            for field, value in self.read(fresh).items():
                self.saved[field][fresh] = value
        self.parked[rows] = True
        self.write(rows, {f.ROOT_POSE: pose, f.ROOT_TWIST: self.world._zeros(len(rows), 6)})

    def thaw(self, rows):
        if self.parked is not None:
            rows = rows[self.parked[rows]]
            if len(rows):
                self.parked[rows] = False
                self.write(rows, {field: value[rows] for field, value in self.saved.items()})

    def read(self, rows):
        full = rows is self.world._all_rows
        selected = slice(None) if full else rows
        physical = self.native.data.root_link_pose_w.torch[selected]
        pose = torch.cat((physical[:, :3] - self.world._origins[selected], wxyz(physical[:, 3:])), dim=1)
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
        if self.parked is not None:
            parked = self.parked[rows]
            for field, value in out.items():
                out[field] = torch.where(parked.reshape((len(rows),) + (1,) * (value.ndim-1)), self.saved[field][rows], value)
        return out

    def write(self, rows, patch):
        q = patch.get(f.JOINT_POS)
        vel = patch.get(f.JOINT_VEL)
        if q is not None and not self.scalar:
            chunks = []
            for start, nq, _, _ in self.slices.values():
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
            native = torch.cat((pose[:, :3] + self.world._origins[rows], xyzw(pose[:, 3:])), dim=1)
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

    def set_actuator_draw(self, name, field, rows, values):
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

    def update_targets(self, rows):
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
