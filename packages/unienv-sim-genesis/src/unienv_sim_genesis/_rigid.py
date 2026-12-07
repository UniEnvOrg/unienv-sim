"""Genesis rigid-entity bindings: generalized coordinates and per-actuator drives."""
from collections import Counter
from math import inf

import genesis as gs
import numpy as np
import torch

from unienv_sim.state import fields as f
from unienv_sim.world import EntityIndex

TARGETS = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


def rotate(q, v):
    cross = 2 * torch.linalg.cross(q[..., 1:], v)
    return v + q[..., :1] * cross + torch.linalg.cross(q[..., 1:], cross)


def limit(*bounds):
    return min((float(x) for x in bounds if x is not None), default=inf)


class Rigid:
    def __init__(self, native, ir, world, *, joint_names=None, asset_key=None):
        self.native, self.ir, self.world = native, ir, world
        self.links = [native.get_link(link.name) for link in ir.links]
        self.body_ids = self.ids([link.idx_local for link in self.links])
        self.root = native.get_link(ir.root)
        self.root_index = next(i for i, link in enumerate(ir.links) if link.name == ir.root)
        root_joints = [joint for joint in self.root.joints if joint.type == gs.JOINT_TYPE.FREE]
        self.root_dofs = self.ids([i for joint in root_joints for i in joint.dofs_idx_local])
        self.root_qs = self.ids([i for joint in root_joints for i in joint.qs_idx_local])
        self.qs, self.dofs, starts = [], [], {}
        self._free_frames = []
        joint_ids = []
        q_widths = {"spherical": 4, "floating": 7, "planar": 3}
        v_widths = {"spherical": 3, "floating": 6, "planar": 3}
        joint_names = joint_names or {}
        for joint in ir.movable_joints:
            joints = [native.get_joint(name) for name in joint_names.get(joint.name, (joint.name,))]
            qs = [i for j in joints for i in j.qs_idx_local]
            dofs = [i for j in joints for i in j.dofs_idx_local]
            if (len(qs), len(dofs)) != (q_widths.get(joint.type, 1), v_widths.get(joint.type, 1)):
                raise ValueError(f"Genesis joint {joint.name!r} does not match its canonical coordinate widths")
            if joint.type == "floating":
                self._free_frames.append((len(self.dofs), world._array(joint.origin.quat)))
            joint_ids.append(joints[0].idx)
            starts[joint.name] = (joint, dofs)
            self.qs.extend(qs)
            self.dofs.extend(dofs)
        self.qs, self.dofs = self.ids(self.qs), self.ids(self.dofs)
        self.index = EntityIndex(tuple(starts), tuple(link.name for link in ir.links), tuple(joint_ids),
                                 tuple(link.idx for link in self.links))
        self.targets = {key: world._zeros((world.batch_size, len(ir.actuators))) for key in TARGETS.values()} if ir.actuators else {}
        self.joint_dofs = {name: tuple(dofs) for name, (_, dofs) in starts.items()}
        self.drive_overrides = {}
        sampled_kp = {b.target for b in world._override_plans.get(asset_key, ())
                      if b.scope == "actuator" and b.field == "kp"}
        self._q_offset = self.world._zeros((native.n_dofs,))
        scalar = [(native.get_joint(joint.name).qs_idx_local[0], dofs[0])
                  for joint, dofs in starts.values() if len(dofs) == 1]
        if scalar:
            qs, dofs = zip(*scalar)
            self._q_offset[list(dofs)] = native.get_qpos(qs)[0] - native.get_dofs_position(dofs)[0]
        self.native_drives = {kind: [] for kind in TARGETS}
        self.force_drives = {}
        counts = Counter(a.joint for a in ir.actuators)
        for i, a in enumerate(ir.actuators):
            joint, dofs = starts[a.joint]
            if len(dofs) != 1:
                raise ValueError(f"Genesis actuator {a.name!r} needs a scalar joint transmission")
            dof = dofs[0]
            limits = joint.limits
            effort = limit(a.effort_limit, getattr(limits, "effort", None))
            vel = limit(a.velocity_limit, getattr(limits, "velocity", None))
            self._validate_bounds(a, vel)
            simple = counts[a.joint] == 1 and a.effort_bias == 0 and (a.kind != "velocity" or (a.kp == 0 and a.joint not in sampled_kp))
            if simple:
                kp, kd = (a.kp, a.kd) if a.kind != "effort" else (0., 0.)
                native.set_dofs_kp([kp], (dof,))
                native.set_dofs_kv([kd], (dof,))
                native.set_dofs_force_range([-effort], [effort], (dof,))
                self.native_drives[a.kind].append((i, dof, vel))
            else:
                self.force_drives.setdefault(dof, []).append((i, effort, vel))
                # Clip individual transmissions before summing, then honor the joint limit.
                joint_effort = limit(getattr(limits, "effort", None))
                native.set_dofs_force_range([-joint_effort], [joint_effort], (dof,))
        self.last_parked = None
        self.saved = None

    def ids(self, ids):
        return torch.as_tensor(ids, dtype=torch.long, device=self.world.device)

    @staticmethod
    def _command_bounds(a, velocity_limit, ctrl_range, *, value=None):
        ratio = a.gear * a.effort_gain if a.kind == "effort" else (a.control_scale / a.gear if a.gear else 0.)
        if ratio == 0.:
            return 0., 0.
        bounds = a.ctrl_range if ctrl_range is None else ctrl_range.unbind(-1)
        lo, hi = -inf, inf
        if bounds is not None:
            lo, hi = bounds[0] * ratio, bounds[1] * ratio
            if ratio < 0.:
                lo, hi = hi, lo
        if a.kind == "velocity":
            if isinstance(velocity_limit, torch.Tensor) or isinstance(lo, torch.Tensor):
                template = value if value is not None else next(x for x in (velocity_limit, lo) if isinstance(x, torch.Tensor))
                cast = lambda x: torch.as_tensor(x, device=template.device, dtype=template.dtype)
                lo, hi = torch.maximum(cast(lo), -cast(velocity_limit)), torch.minimum(cast(hi), cast(velocity_limit))
            else:
                lo, hi = max(lo, -velocity_limit), min(hi, velocity_limit)
        return lo, hi

    @classmethod
    def _validate_bounds(cls, a, velocity_limit, ctrl_range=None):
        if a.kind == "velocity":
            lo, hi = cls._command_bounds(a, velocity_limit, ctrl_range)
            invalid = lo > hi
            if bool(invalid.any() if isinstance(invalid, torch.Tensor) else invalid):
                raise ValueError(f"Genesis actuator {a.name!r}: ctrl_range and velocity_limit do not intersect "
                                 "in physical command units")

    @classmethod
    def command(cls, a, value, velocity_limit, ctrl_range=None):
        # Intersect in physical units; clipping one interval after the other
        # can violate the first one, especially with signed transmission gains.
        lo, hi = cls._command_bounds(a, velocity_limit, ctrl_range, value=value)
        return value.clamp(lo, hi)

    def validate_sampled_bounds(self, rows):
        for _, drives in self.native_drives.items():
            for i, _, vel in drives:
                self._validate_drive(i, vel, rows)
        for drives in self.force_drives.values():
            for i, _, vel in drives:
                self._validate_drive(i, vel, rows)

    def _validate_drive(self, i, vel, rows):
        self._validate_bounds(self.ir.actuators[i], self.drive_value(i, "velocity_limit", vel, rows),
                              self.drive_value(i, "ctrl_range", None, rows))

    def drive_value(self, index, field, nominal, rows):
        array = self.drive_overrides.get((index, field))
        return nominal if array is None else array[rows]

    def set_sampled_drive(self, index, field, value, rows):
        a = self.ir.actuators[index]
        joint = next(j for j in self.ir.movable_joints if j.name == a.joint)
        dof, = self.joint_dofs[a.joint]
        if field == "velocity_limit":
            value = value.clamp(max=limit(getattr(joint.limits, "velocity", None)))
        if field == "effort_limit":
            value = value.clamp(max=limit(getattr(joint.limits, "effort", None)))
        if dof not in self.force_drives and field in {"kp", "kd", "effort_limit"}:
            value = value[:, None]
            if field == "effort_limit":
                self.native.set_dofs_force_range(-value, value, (dof,), rows)
            else:
                setter = self.native.set_dofs_kp if field == "kp" else self.native.set_dofs_kv
                setter(value, (dof,), rows)
        else:
            # All rows are initialized at build; later writes affect just the mask.
            if (index, field) not in self.drive_overrides:
                self.drive_overrides[index, field] = self.world._zeros((self.world.batch_size, *value.shape[1:]))
            self.drive_overrides[index, field][rows] = value

    def apply_targets(self, rows):
        for kind, drivers in self.native_drives.items():
            if not drivers:
                continue
            values = torch.stack([self.command(self.ir.actuators[i], self.targets[TARGETS[kind]][rows, i],
                                               self.drive_value(i, "velocity_limit", vel, rows),
                                               self.drive_value(i, "ctrl_range", None, rows))
                                  for i, _, vel in drivers], dim=1)
            if kind == "position":
                values -= self._q_offset[[dof for _, dof, _ in drivers]]
            control = {"position": self.native.control_dofs_position, "velocity": self.native.control_dofs_velocity,
                       "effort": self.native.control_dofs_force}[kind]
            control(values, self.ids([dof for _, dof, _ in drivers]), rows)

    def apply_combined_forces(self):
        if not self.force_drives:
            return
        ids = self.ids(list(self.force_drives))
        pos = self.native.get_dofs_position(ids) + self._q_offset[ids]
        vel = self.native.get_dofs_velocity(ids)
        net = torch.zeros_like(pos)
        for col, drivers in enumerate(self.force_drives.values()):
            for i, bound, vel_limit in drivers:
                a = self.ir.actuators[i]
                rows = slice(None)
                u = self.command(a, self.targets[TARGETS[a.kind]][:, i],
                                 self.drive_value(i, "velocity_limit", vel_limit, rows),
                                 self.drive_value(i, "ctrl_range", None, rows))
                kp = self.drive_value(i, "kp", a.kp, rows)
                kd = self.drive_value(i, "kd", a.kd, rows)
                if a.kind == "position":
                    u = kp * (u - pos[:, col]) - kd * vel[:, col]
                elif a.kind == "velocity":
                    u = kd * (u - vel[:, col]) - kp * pos[:, col]
                bound = self.drive_value(i, "effort_limit", bound, rows)
                net[:, col] += (u + a.effort_bias).clamp(-bound, bound)
        self.native.control_dofs_force(net, ids)

    def _free_linear_frames(self, velocities, *, to_parent):
        if not self._free_frames:
            return velocities
        values = velocities.clone()
        for start, quat in self._free_frames:
            if not to_parent:
                quat = torch.cat((quat[:1], -quat[1:]))
            cols = slice(start, start + 3)
            values[:, cols] = rotate(quat.expand(len(values), 4), values[:, cols])
        return values

    def read(self, rows, *, physical=False):
        n = self.native
        body_pose = torch.cat((n.get_links_pos(self.body_ids, rows), n.get_links_quat(self.body_ids, rows)), dim=-1)
        root_pose = body_pose[:, self.root_index].clone()
        if len(self.root_dofs):
            v = n.get_dofs_velocity(self.root_dofs, rows)
            twist = torch.cat((v[:, :3], rotate(root_pose[:, 3:], v[:, 3:])), dim=-1)
        else:
            twist = torch.zeros_like(root_pose[:, :6])
        data = {f.ROOT_POSE: root_pose, f.ROOT_TWIST: twist}
        if len(self.qs):
            data[f.JOINT_POS] = n.get_qpos(self.qs, rows)
            data[f.JOINT_VEL] = self._free_linear_frames(n.get_dofs_velocity(self.dofs, rows), to_parent=True)
        data.update({key: buf[rows] for key, buf in self.targets.items()})
        data[f.BODY_POSE] = body_pose
        if self.saved is not None and not physical:
            parked = self.last_parked[rows]
            for key, val in self.saved.items():
                if key in data:
                    shape = (len(rows),) + (1,) * (val.ndim - 1)
                    data[key] = torch.where(parked.reshape(shape), val[rows], data[key])
        return data

    def write(self, rows, data):
        if not len(rows):
            return
        n = self.native
        twist = data.get(f.ROOT_TWIST)
        if f.ROOT_POSE in data:
            pose = data[f.ROOT_POSE]
            if twist is None and len(self.root_dofs):
                v = n.get_dofs_velocity(self.root_dofs, rows)
                twist = torch.cat((v[:, :3], rotate(self.root.get_quat(rows), v[:, 3:])), dim=-1)
            if len(self.root_dofs):
                # A root FREE joint uses world position and quaternion regardless of the articulation.
                n.set_qpos(pose, self.root_qs, rows, zero_velocity=False)
            else:
                n.set_pos(pose[:, :3], rows, zero_velocity=False, skip_forward=True)
                n.set_quat(pose[:, 3:], rows, zero_velocity=False)
        if f.JOINT_POS in data:
            n.set_qpos(data[f.JOINT_POS], self.qs, rows, zero_velocity=False)
        if twist is not None and len(self.root_dofs):
            q = self.root.get_quat(rows)
            local = rotate(torch.cat((q[:, :1], -q[:, 1:]), dim=-1), twist[:, 3:])
            n.set_dofs_velocity(torch.cat((twist[:, :3], local), dim=-1), self.root_dofs, rows)
        if f.JOINT_VEL in data:
            n.set_dofs_velocity(self._free_linear_frames(data[f.JOINT_VEL], to_parent=False), self.dofs, rows)
        for key in self.targets.keys() & data.keys():
            self.targets[key][rows] = data[key]
        if self.targets.keys() & data.keys():
            self.apply_targets(rows)

    def freeze(self, rows, pose, *, capture):
        if not len(rows):
            return
        if self.saved is None:
            self.saved = self.read(self.world._rows(None), physical=True)
            self.last_parked = torch.zeros(self.world.batch_size, dtype=torch.bool, device=self.world.device)
        if capture:
            data = self.read(rows, physical=True)
            for k in self.saved:
                self.saved[k][rows] = data[k]
        data = {f.ROOT_POSE: pose, f.ROOT_TWIST: self.world._zeros((len(rows), 6))}
        if len(self.dofs):
            data[f.JOINT_POS] = self.saved[f.JOINT_POS][rows]
            data[f.JOINT_VEL] = self.world._zeros((len(rows), len(self.dofs)))
        self.write(rows, data)
        self.last_parked[rows] = True

    def unpark(self, rows):
        if self.saved is None or not len(rows):
            return
        rows = rows[self.last_parked[rows]]
        self.write(rows, {key: val[rows] for key, val in self.saved.items()})
        self.last_parked[rows] = False
