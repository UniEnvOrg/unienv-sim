"""Canonical coordinates and actuation for one cloned USD entity."""
from collections import Counter
import math

import torch

from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices
from unienv_sim.world.index import EntityIndex

TARGET = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


def xyzw(q):
    return q[..., [1, 2, 3, 0]]


def wxyz(q):
    return q[..., [3, 0, 1, 2]]


def rotation_vector(q):
    q = torch.where(q[..., :1] < 0, -q, q)
    v = q[..., 1:]
    s = v.norm(dim=-1, keepdim=True)
    angle = 2 * torch.atan2(s, q[..., :1])
    return v * torch.where(s > 1e-7, angle / s, 2)


def quaternion(v):
    angle = v.norm(dim=-1, keepdim=True)
    return torch.cat((torch.cos(angle / 2), (.5 * torch.sinc(angle / (2 * math.pi))) * v), dim=-1)


def drive_plan(ir):
    """Use implicit drives for ordinary servo joints; keep independent limits for compound drives."""
    count = Counter(a.joint for a in ir.actuators)
    return {a.joint: a for a in ir.actuators if count[a.joint] == 1 and a.kind != "effort"
            and (a.kind != "velocity" or not a.kp) and not a.effort_bias}


def bound(*limits):
    return min((x for x in limits if x is not None), default=float("inf"))


def command(a, value, joint):
    if a.kind == "velocity":
        limit = bound(a.velocity_limit, getattr(joint.limits, "velocity", None))
        value = value.clamp(-limit, limit)
    ratio = a.gear * a.effort_gain if a.kind == "effort" else (a.control_scale / a.gear if a.gear else 0.)
    if ratio == 0:
        return torch.zeros_like(value)
    return (value / ratio).clamp(*a.ctrl_range) * ratio if a.ctrl_range is not None else value


class Binding:
    def __init__(self, world, ir, native, fixed, pose, joints, bodies):
        self.w, self.ir, self.native, self.fixed = world, ir, native, fixed
        self.pose = world._array(pose).clone()
        self.targets = {key: world._zeros(world.batch_size, len(ir.actuators)) for key in TARGET.values()} if ir.actuators else {}
        names = tuple(j.name for j in ir.movable_joints)
        self.slices = joint_slices(ir)
        native_names = tuple(native.joint_names) if names else ()
        self.joints = {}
        for name, (_, _, _, width) in self.slices.items():
            label = joints[name]
            ids = tuple(i for i, n in enumerate(native_names) if n == label or n.startswith(label + ":"))
            if len(ids) != width:
                raise NotImplementedError(f"Isaac Lab joint {name!r} needs {width} DOFs; {label!r} in {native_names!r}")
            self.joints[name] = ids
        self.dofs = world._ids_tensor([i for ids in self.joints.values() for i in ids])
        body_names = tuple(b.name for b in ir.links)
        self.welded_static = not names and fixed and len(bodies) > 1
        order = tuple(native.body_names) if names else (bodies[ir.root],)
        ids = tuple(order.index(bodies[name]) for name in body_names)
        self.index = EntityIndex(names, body_names, tuple(self.joints[n][0] for n in names), ids)
        self.joint_specs = {j.name: j for j in ir.movable_joints}
        self.servo = drive_plan(ir)
        self.explicit = tuple((i, a, self.joints[a.joint][0], self.joint_specs[a.joint])
                              for i, a in enumerate(ir.actuators) if a.joint not in self.servo)
        self.servos = tuple((i, a, self.joints[a.joint][0], self.joint_specs[a.joint])
                           for i, a in enumerate(ir.actuators) if a.joint in self.servo)
        self.saved = None
        self.parked = None
        self.scalar = all(nq == nv == 1 for _, nq, _, nv in self.slices.values())

    def positions(self, rows):
        q = self.native.data.joint_pos.torch[rows][:, self.dofs]
        if self.scalar:
            return q
        return torch.cat([quaternion(q[:, v:v+nv]) if nq == 4 else q[:, v:v+nv]
                          for _, nq, v, nv in self.slices.values()], dim=1)

    def freeze(self, rows, pose):
        if not len(rows):
            return
        if self.saved is None:
            self.saved = self.read(self.w._rows(None))
            self.parked = torch.zeros(self.w.batch_size, dtype=torch.bool, device=self.w.device)
        fresh = ~self.parked[rows]
        if fresh.any():
            for field, value in self.read(rows[fresh]).items():
                self.saved[field][rows[fresh]] = value
        self.parked[rows] = True
        self.write(rows, {f.ROOT_POSE: pose, f.ROOT_TWIST: self.w._zeros(len(rows), 6)})

    def thaw(self, rows):
        if self.parked is not None:
            rows = rows[self.parked[rows]]
            if len(rows):
                self.parked[rows] = False
                self.write(rows, {field: value[rows] for field, value in self.saved.items()})

    def read(self, rows):
        pose = self.pose[rows]
        velocity = self.w._zeros(len(rows), 6)
        if self.native is not None:
            physical = self.native.data.root_link_pose_w.torch[rows]
            pose = torch.cat((physical[:, :3] - self.w._origins[rows], wxyz(physical[:, 3:])), dim=1)
            if not self.fixed:
                velocity = self.native.data.root_link_vel_w.torch[rows].clone()
        out = {f.ROOT_POSE: pose, f.ROOT_TWIST: velocity, **{k: a[rows] for k, a in self.targets.items()}}
        if self.joints:
            q = self.positions(rows)
            vel = self.native.data.joint_vel.torch[rows][:, self.dofs]
            # Joint frames authored by the USD exporter align X to the IR axis. See _usd.py.
            out[f.JOINT_POS], out[f.JOINT_VEL] = q, vel
        if self.parked is not None:
            parked = self.parked[rows]
            for field, value in out.items():
                out[field] = torch.where(parked.reshape((len(rows),) + (1,) * (value.ndim-1)), self.saved[field][rows], value)
        return out

    def write(self, rows, patch):
        if f.ROOT_POSE in patch:
            pose = patch[f.ROOT_POSE]
            self.pose[rows] = pose
            if self.native is not None:
                native = torch.cat((pose[:, :3] + self.w._origins[rows], xyzw(pose[:, 3:])), dim=1)
                self.native.write_root_link_pose_to_sim_index(root_pose=native.contiguous(), env_ids=rows)
        if not self.fixed and f.ROOT_TWIST in patch:
            self.native.write_root_link_velocity_to_sim_index(root_velocity=patch[f.ROOT_TWIST].contiguous(), env_ids=rows)
        if f.JOINT_POS in patch:
            q = patch[f.JOINT_POS]
            if not self.scalar:
                q = torch.cat([rotation_vector(q[:, start:start+nq]) if nq == 4 else q[:, start:start+nq]
                               for start, nq, _, _ in self.slices.values()], dim=1)
            self.native.write_joint_position_to_sim_index(position=q.contiguous(), joint_ids=self.dofs, env_ids=rows)
        if f.JOINT_VEL in patch:
            self.native.write_joint_velocity_to_sim_index(velocity=patch[f.JOINT_VEL].contiguous(), joint_ids=self.dofs, env_ids=rows)
        for key in self.targets.keys() & patch.keys():
            self.targets[key][rows] = patch[key]
        if self.targets.keys() & patch.keys():
            self.update_targets(rows)

    def update_targets(self, rows):
        for kind in ("position", "velocity"):
            batch = [(i, a, dof, j) for i, a, dof, j in self.servos if a.kind == kind]
            if batch:
                value = torch.stack([command(a, self.targets[TARGET[kind]][rows, i], j) for i, a, _, j in batch], -1)
                getattr(self.native.actuators.target_command, f"set_{kind}_index")(
                    value=value, joint_ids=self.w._ids_tensor([dof for _, _, dof, _ in batch]), env_ids=rows)

    def step(self):
        if self.native is None:
            return
        if self.explicit:
            q, v = self.native.data.joint_pos.torch, self.native.data.joint_vel.torch
            efforts = torch.zeros_like(v)
            for i, a, dof, j in self.explicit:
                u = command(a, self.targets[TARGET[a.kind]][:, i], j)
                if a.kind == "position":
                    u = a.kp * (u - q[:, dof]) - a.kd * v[:, dof]
                elif a.kind == "velocity":
                    u = a.kd * (u - v[:, dof]) - a.kp * q[:, dof]
                limit = bound(a.effort_limit, getattr(j.limits, "effort", None))
                efforts[:, dof] += (u + a.effort_bias).clamp(-limit, limit)
            for _, _, dof, j in self.explicit:
                limit = bound(getattr(j.limits, "effort", None))
                efforts[:, dof].clamp_(-limit, limit)
            self.native.actuators.target_command.set_effort_index(value=efforts)
        self.native.write_data_to_sim()
