"""Genesis rigid-entity bindings: generalized coordinates and per-actuator drives."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from math import inf
from functools import partial

import genesis as gs
import torch
from unienv_interface.backends.pytorch import PyTorchComputeBackend as xp
from unienv_sim.assets._mujoco_friction import holds_friction
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import rotate as rotate_vectors
from unienv_sim.world import EntityIndex
from unienv_sim.world.actuator_binding import refuse_actuator

from unienv_sim.scene.alternatives import SelectionError

from ._asset_parity import PHYSICS_ADAPTER_RULES, native_drive
from ._native_options import hold_sol_params

# These callers already share tensor rank: retain the single Torch cross kernel.
rotate = partial(rotate_vectors, cross_product=torch.linalg.cross)


def limit(*bounds):
    return min((float(x) for x in bounds if x is not None), default=inf)


class RigidBinding:
    """Bind one canonical rigid asset to native coordinates and drive commands."""

    def __init__(self, native, ir, world, *, joint_names=None, asset_key=None):
        self.native, self.ir, self.world = native, ir, world
        starts = self._index_coordinates(native, ir, world, joint_names)
        self.targets = {key: world._zeros((world.batch_size, len(ir.actuators))) for key in f.ACTUATOR_TARGET_FIELDS.values()} if ir.actuators else {}
        self.joint_dofs = {name: tuple(dofs) for name, (_, dofs) in starts.items()}
        self.drive_overrides = {}
        sampled_kp = {b.target for b in world.physics_plan.override_bindings.get(asset_key, ())
                      if b.scope == "actuator" and b.field == "kp"}
        self._q_offset = self.world._zeros((native.n_dofs,))
        scalar = [(native.get_joint(joint.name).qs_idx_local[0], dofs[0])
                  for joint, dofs in starts.values() if len(dofs) == 1]
        if scalar:
            qs, dofs = zip(*scalar)
            self._q_offset[list(dofs)] = native.get_qpos(qs)[0] - native.get_dofs_position(dofs)[0]
        self._bind_drives(native, ir, starts, sampled_kp)
        self.spring_modes = self._bind_springs(native, ir, starts, asset_key)
        self._command_tables(native, ir, world)
        self._force_ids = self.ids(list(self.force_drives))
        self.last_parked = None
        self.saved = None

    def _index_coordinates(self, native, ir, world, joint_names):
        """Prepare native local and solver-global gathers once per build."""
        self.links = [native.get_link(link.name) for link in ir.links]
        body_indices = [link.idx for link in self.links]
        self._body_indices = body_indices[0] if len(body_indices) == 1 else self.ids(body_indices)
        self.body_ids = self.ids([link.idx_local for link in self.links])
        self.root = native.get_link(ir.root)
        self.root_index = next(i for i, link in enumerate(ir.links) if link.name == ir.root)
        root_joints = [joint for joint in self.root.joints if joint.type == gs.JOINT_TYPE.FREE]
        self.root_dofs = self.ids([i for joint in root_joints for i in joint.dofs_idx_local])
        self.root_qs = self.ids([i for joint in root_joints for i in joint.qs_idx_local])
        self.qs, self.dofs, starts = [], [], {}
        self._free_frames = []
        self.friction_hold = []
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
            if holds_friction(joint):
                # Use the resolved native joint, including any URDF name mapping.
                joints[0].set_sol_params(hold_sol_params(world))
                self.friction_hold.append(joint.name)
            joint_ids.append(joints[0].idx)
            starts[joint.name] = (joint, dofs)
            self.qs.extend(qs)
            self.dofs.extend(dofs)
        self.qs, self.dofs = self.ids(self.qs), self.ids(self.dofs)
        self._qs_global = self.qs + native.q_start
        self._dofs_global = self.dofs + native.dof_start
        self._root_dofs_global = self.root_dofs + native.dof_start
        self._root_qs_global = self.root_qs + native.q_start

        # Singleton writes accept host scalars; cache them before the hot path.
        def native_ids(indices):
            return indices if len(indices) != 1 else int(indices.cpu().item())
        self._write_qs = native_ids(self._qs_global)
        self._write_dofs = native_ids(self._dofs_global)
        # Genesis uses a Python integer to read a singleton column, converting a
        # one-element tensor with .item(). Reuse the already bound write indices.
        # One solver write covers root and articulated velocities.
        self._write_root_and_joints_vel = torch.cat((self._root_dofs_global, self._dofs_global))
        # Repin uses native-local columns; the batched path uses solver-global ones.
        self._park_qs = torch.cat((self.root_qs, self.qs))
        self._park_qs_global = self._park_qs + native.q_start
        self._park_columns = tuple(self._park_qs_global.tolist())
        self.index = EntityIndex(tuple(starts), tuple(link.name for link in ir.links), tuple(joint_ids),
                                 tuple(link.idx for link in self.links))
        return starts

    def _bind_drives(self, native, ir, starts, sampled_kp):
        self.native_drives = {kind: [] for kind in f.ACTUATOR_TARGET_FIELDS}
        self.force_drives = {}
        counts = Counter(a.joint for a in ir.actuators)
        # Genesis 1.5 interprets URDF effort=0 as unbounded; retain the
        # authored physical limit even on a joint without a portable drive.
        for name, (joint, dofs) in starts.items():
            if name not in counts and dofs and getattr(joint.limits, "effort", None) == 0.:
                native.set_dofs_force_range([0.] * len(dofs), [0.] * len(dofs), dofs)
        for i, a in enumerate(ir.actuators):
            joint, dofs = starts[a.joint]
            if len(dofs) != 1:
                raise ValueError(f"Genesis actuator {a.name!r} needs a scalar joint transmission")
            dof = dofs[0]
            limits = joint.limits
            effort = limit(a.effort_limit, getattr(limits, "effort", None))
            vel = limit(a.velocity_limit, getattr(limits, "velocity", None))
            self._validate_bounds(a, vel)
            simple = native_drive(a, counts, sampled_kp)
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

    def _bind_springs(self, native, ir, starts, asset_key):
        modes = {}
        driven = {drive.joint for drive in ir.actuators}
        for name, (joint, dofs) in starts.items():
            if not joint.stiffness:
                continue
            dof, = dofs
            rest = joint.springref - float(self._q_offset[dof])
            if rest == 0.:
                native.set_dofs_stiffness((joint.stiffness,), dofs)
                modes[name] = "native"
            elif name not in driven and getattr(joint.limits, "effort", None) != 0.:
                # Genesis q-local passive stiffness has zero rest. An unlimited
                # native position mode gives the same force law at nonzero rest.
                native.set_dofs_kp((joint.stiffness,), dofs)
                native.set_dofs_kv((0.,), dofs)  # joint.damping is already passive
                native.set_dofs_force_range((-inf,), (inf,), dofs)
                native.control_dofs_position((rest,), dofs)
                modes[name] = "drive"
            else:
                message = f"Genesis {asset_key}/{name}: nonzero native spring rest requires a dedicated non-disabled drive"
                item = PHYSICS_ADAPTER_RULES.decide("physics.genesis.joint_spring.unsupported", f"entity/{asset_key}/{name}",
                                                   detail=message, consumer="genesis:physics", role="physics")
                raise SelectionError(message, items=(item,))
        return modes

    def _command_tables(self, native, ir, world):
        self._native_commands = {}
        self._velocity_bias = False
        for kind, drivers in self.native_drives.items():
            if drivers:
                acts, dofs, limits = zip(*drivers)
                low, high = zip(*(self._command_bounds(ir.actuators[i], vel, None) for i, vel in zip(acts, limits)))
                dofs = self.ids(dofs) + native.dof_start
                self._native_commands[kind] = (self.ids(acts), dofs, world._array(low), world._array(high))

    def ids(self, ids: Sequence[int] | torch.Tensor) -> torch.Tensor:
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
                def operand(x):
                    return x.to(device=template.device, dtype=template.dtype) if isinstance(x, torch.Tensor) else float(x)

                velocity_limit = operand(velocity_limit)
                lo = xp.maximum(operand(lo), -velocity_limit)
                hi = xp.minimum(operand(hi), velocity_limit)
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

    def apply_targets(self, rows, *, kind=None):
        solver = self.world.native.rigid_solver
        for command, (acts, dofs, lo, hi) in self._native_commands.items():
            if kind is not None and command != kind:
                continue
            select = slice(None) if rows is None else rows
            if not self.drive_overrides:
                values = self.targets[f.ACTUATOR_TARGET_FIELDS[command]][select][:, acts].clamp(lo, hi)
            else:
                drivers = self.native_drives[command]
                values = torch.stack([self.command(self.ir.actuators[i], self.targets[f.ACTUATOR_TARGET_FIELDS[command]][select, i],
                                                   self.drive_value(i, "velocity_limit", vel, select),
                                                   self.drive_value(i, "ctrl_range", None, select))
                                      for i, _, vel in drivers], dim=1)
            if command == "position":
                values -= self._q_offset[dofs - self.native.dof_start]
            # Prevalidated columns. Use a host scalar for singleton indices so
            # Genesis doesn't call .item() on a one-element CUDA tensor.
            native_cols = self.native_drives[command][0][1] + self.native.dof_start if len(dofs) == 1 else dofs
            # Genesis 1.5 velocity mode ignores act_bias[0]. All native velocity
            # drives have zero Kp, so the PD mode preserves the clamped velocity
            # command and damping while admitting the feedforward bias.
            if command == "velocity" and self._velocity_bias:
                solver.control_dofs_position_velocity(torch.zeros_like(values), values, native_cols, rows)
                continue
            control = {"position": solver.control_dofs_position, "velocity": solver.control_dofs_velocity,
                       "effort": solver.control_dofs_force}[command]
            control(values, native_cols, rows)

    def bind_gravity_feedforward(self, entity, ids):
        """Bind the native subtree mask once; masses, COMs and axes may change per row."""
        native = self.native
        solver = native.solver
        drives = [self.ir.actuators[i] for i in ids]
        dofs = [self.joint_dofs[a.joint][0] for a in drives]
        if native.get_dofs_act_bias(dofs)[0].ndim != 2:
            refuse_actuator(self.world, entity, drives[0].name,
                            "Declare gravity_compensation before building the world to reserve batched DOF data")
        for drive, dof in zip(drives, dofs):
            if dof in self.force_drives:
                refuse_actuator(self.world, entity, drive.name, "gravity_compensation requires a native Genesis servo")
        self._velocity_bias |= drives[0].kind == "velocity"
        joints = [native.get_joint(a.joint) for a in drives]
        joint_ids = [j.idx for j in joints]
        hinge = self.world._array([j.type == gs.JOINT_TYPE.REVOLUTE for j in joints], dtype=torch.bool)
        owners = {joint.idx: link.idx for link in native.links for joint in link.joints}
        rows = {}
        for row, j in enumerate(joint_ids):
            rows.setdefault(owners[j], []).append(row)
        # Include all descendants in the articulated assembly, not grasped objects.
        links = list(solver.links)
        parents = {link.idx: link.parent_idx for link in links}
        mask = [[0.] * len(links) for _ in drives]
        for col, link in enumerate(links):
            idx = link.idx
            while idx in parents:
                for row in rows.get(idx, ()):
                    mask[row][col] = 1.
                idx = parents[idx]
        # Keep the per-step gathers proportional to the selected subtrees,
        # even in scenes with many other entities.
        active = [i for i in range(len(links)) if any(row[i] for row in mask)]
        subtree = self.world._array([[row[i] for i in active] for row in mask])
        link_ids = [links[i].idx for i in active]

        def apply(scale, mask=None):
            envs = None if mask is None else self.world._rows(mask)
            if envs is not None and not len(envs):
                return
            bias, kp, kv = native.get_dofs_act_bias(dofs, envs)
            if not scale:
                native.set_dofs_act_bias(torch.zeros_like(bias), kp, kv, dofs, envs)
                return
            com = solver.get_links_pos(link_ids, ref=gs.link_ref_frame.link_COM)
            mass = solver.get_links_mass(link_ids).to(com)
            gravity = solver.get_gravity().to(com)[..., None, :]
            anchor = solver.get_joints_anchor_pos(joint_ids).to(com)
            axis = solver.get_joints_anchor_axis(joint_ids).to(com)
            total = mass @ subtree.T
            moment = subtree @ (mass[..., None] * com) - total[..., None] * anchor
            torque = -(torch.linalg.cross(axis, moment) * gravity).sum(-1)
            force = -total * (axis * gravity).sum(-1)
            native.set_dofs_act_bias(scale * torch.where(hinge, torque, force), kp, kv, dofs)

        return apply

    def apply_combined_forces(self):
        if not self.force_drives:
            return
        ids = self._force_ids
        pos = self.native.get_dofs_position(ids) + self._q_offset[ids]
        vel = self.native.get_dofs_velocity(ids)
        net = torch.zeros_like(pos)
        for col, drivers in enumerate(self.force_drives.values()):
            for i, bound, vel_limit in drivers:
                a = self.ir.actuators[i]
                rows = slice(None)
                u = self.command(a, self.targets[f.ACTUATOR_TARGET_FIELDS[a.kind]][:, i],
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

    def link_pose_columns(self, indices, rows=None):
        solver = self.world.native.rigid_solver
        return (solver.get_links_pos(indices, rows, relative=True),
                solver.get_links_quat(indices, rows, relative=True))

    def read(self, rows: torch.Tensor | None, *, physical: bool = False) -> dict[str, torch.Tensor]:
        solver = self.world.native.rigid_solver
        pos, quat = self.link_pose_columns(self._body_indices, rows)
        body_pose = torch.cat((pos, quat), dim=-1)
        root_pose = body_pose[:, self.root_index].clone()
        native_rows = slice(None) if rows is None else rows
        if len(self._root_dofs_global):
            v = solver.get_dofs_velocity(self._root_dofs_global, rows)
            twist = torch.cat((v[:, :3], rotate(root_pose[:, 3:], v[:, 3:])), dim=-1)
        else:
            twist = torch.zeros_like(root_pose[:, :6])
        data = {f.ROOT_POSE: root_pose, f.ROOT_TWIST: twist}
        if len(self.qs):
            data[f.JOINT_POS] = solver.get_qpos(self._write_qs, rows)
            vel = solver.get_dofs_velocity(self._write_dofs, rows)
            data[f.JOINT_VEL] = self._free_linear_frames(vel, to_parent=True)
        data.update({key: buf.clone() if rows is None else buf[rows] for key, buf in self.targets.items()})
        data[f.BODY_POSE] = body_pose
        if self.saved is not None and not physical:
            parked = self.last_parked[native_rows]
            for key, val in self.saved.items():
                if key in data:
                    shape = (len(parked),) + (1,) * (val.ndim - 1)
                    data[key] = torch.where(parked.reshape(shape), val[native_rows], data[key])
        return data

    def write(self, rows: torch.Tensor | None, data: dict[str, torch.Tensor]) -> None:
        if rows is not None and not len(rows):
            return
        n = self.native
        solver = self.world.native.rigid_solver
        twist = data.get(f.ROOT_TWIST)
        root_pose, joints = data.get(f.ROOT_POSE), data.get(f.JOINT_POS)
        velocity = data.get(f.JOINT_VEL)
        root_free = len(self.root_dofs) != 0
        if root_pose is not None and not root_free:
            n.set_pos(root_pose[:, :3], rows, zero_velocity=False)
            n.set_quat(root_pose[:, 3:], rows, zero_velocity=False)
        if root_pose is not None and root_free:
            if twist is None:
                # Preserve world angular velocity across the base rotation.
                old = solver.get_dofs_velocity(self._root_dofs_global, rows)
                twist = torch.cat((old[:, :3], rotate(self.root.get_quat(rows), old[:, 3:])), dim=-1)
            qpos, qs = ((root_pose, self._root_qs_global) if joints is None else
                        (torch.cat((root_pose, joints), dim=-1), self._park_qs_global))
        else:
            qpos, qs = joints, self._write_qs
        if qpos is not None:
            # When the velocity write is the last mutation its native setter
            # updates velocities only, so FK must still run on qpos.
            solver.set_qpos(qpos, qs, rows)
        if twist is not None and root_free:
            q = self.root.get_quat(rows)
            local = rotate(torch.cat((q[:, :1], -q[:, 1:]), dim=-1), twist[:, 3:])
            base = torch.cat((twist[:, :3], local), dim=-1)
            if velocity is None:
                solver.set_dofs_velocity(base, self._root_dofs_global, rows)
            else:
                vel = self._free_linear_frames(velocity, to_parent=False)
                solver.set_dofs_velocity(torch.cat((base, vel), dim=-1), self._write_root_and_joints_vel, rows)
        elif velocity is not None:
            solver.set_dofs_velocity(self._free_linear_frames(velocity, to_parent=False), self._write_dofs, rows)
        index = slice(None) if rows is None else rows
        target_keys = self.targets.keys() & data.keys()
        for key in target_keys:
            self.targets[key][index] = data[key]
        if target_keys:
            self.apply_targets(rows)

    def repin(self, rows: torch.Tensor, pose: torch.Tensor) -> None:
        """Reassert an existing park without re-reading L0 or doing FK twice."""
        if not len(self.root_dofs):
            self.freeze(rows, pose, capture=False)
            return
        # set_qpos also zeroes all entity velocities (including root twist).
        # A separate velocity write would repeat that work.
        qs = self.root_qs
        if len(self.qs):
            qs = self._park_qs
            pose = torch.cat((pose, self.saved[f.JOINT_POS][rows]), dim=-1)
        self.native.set_qpos(pose, qs, rows, zero_velocity=True)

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
