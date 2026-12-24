"""CPU MuJoCo world backed by native Batch or live MjData rows."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from unienv_interface.space import DictSpace
from unienv_sim.assets.asset import Assets
from unienv_sim.errors import NativeStateMismatch
from unienv_sim.scene.sample import SceneSample, mask_ids
from unienv_sim.scene.spec import SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.fields import StateDict
from unienv_sim.state.kinematics import rotate, body_poses_from_joints
from unienv_sim.state.layout import (
    quaternion_slices,
    resolve_actuator_ids,
    split_slot_assets,
)
from unienv_sim.state.slots import assign_active_choices, assign_choice_in_place, set_empty_slot_pose, slot_choice_out_of_range
from unienv_sim.state.spaces import deformable_state_space, entity_state_space
from unienv_sim.state.arrays import to_numpy
from unienv_sim.world import Renderer, SimWorld
from unienv_sim.world._target_schedule import PositionRamps
from unienv_sim.world.sim_world import ActuatorTargetKind, Role

from .contacts import PARKED_PAIR_MARGIN, parked_pair_groups
from ._batched import simulation_rows, worker_count
from ._render import ClassicGL, rotation
from ._tactile import prepare as prepare_tactile
from ._tactile import tactile
from ._speed import bind_velocity_clamp, first_request, require_callback_free, require_plugin_free
from ._validate import validate_build
from .assembly import attach_entities, iter_sampled_properties
from .bindings import (
    build_state_spaces,
)
from .checkpoint import Checkpoint
from .components import BodyProperties, object_property
from .flex import attach_flexes, cloth_contact, configure_flex
from .model import Part, mj
from .options import apply_physics_options, new_spec, observe, physics_options
from .overrides import (
    CONSTANT_FIELDS,
    apply_native_overrides,
    bind_native_overrides,
    prepare_native_drives,
)
from .scaling import validate_scene_scales
from .sensors import wrench
from .spec import BACKEND
from .world_hooks import FamilyWorldMixin


def _span(ids, *, ordered=True):
    """Use a view for contiguous, increasing IDs; retain packed arbitrary masks."""
    n = len(ids)
    if n and ids[-1] - ids[0] + 1 == n and (ordered or np.all(np.diff(ids) == 1)):
        return slice(ids[0], ids[-1] + 1)
    return ids


def _axes(rows, columns):
    if isinstance(rows, slice) or isinstance(columns, slice):
        return rows, columns
    return np.ix_(rows, columns)


@dataclass
class _CpuPart(Part):
    allow_packed_control = True

    q_columns: slice | np.ndarray | None = None
    v_columns: slice | np.ndarray | None = None
    has_virtual_bodies: bool = False
    body_dest: slice | np.ndarray | None = None
    body_source: slice | np.ndarray | None = None
    parked: np.ndarray | None = None


class _CpuRamps(PositionRamps):
    """Robot targets are ordinary parts, not object slots. Bind gears once."""

    def __init__(self, cache, part):
        super().__init__(cache)
        self.addresses = np.asarray(part.control_addresses)
        self.scales = np.asarray([scale for _, scale in part.control])
        self.samples = None

    def reset(self, rows, values):
        self.samples = None
        super().reset(rows, values)

    def release(self, cache, columns, values, switch, tick, ticks):
        self.samples = None
        super().release(cache, columns, values, switch, tick, ticks)
        # Amortize NumPy dispatch while every column is moving. Stop at the
        # first completion. A release (even mid-period) or reset invalidates
        # the block. Keep tick fractions + scaled ctrl + commands under 1 MiB.
        span = int((self.length - self.step).min())
        if span <= 0 or (20 * span + 12) * cache.size > 1024**2:
            return
        fraction = np.arange(1, span + 1, dtype=np.float64)[:, None, None] + self.step
        fraction /= self.length
        ctrl = (self.target - self.start) * fraction
        ctrl += self.start
        commands = ctrl.astype(np.float32)
        np.copyto(commands[-1], self.target, where=fraction[-1] == 1.)
        np.multiply(commands, self.scales, out=ctrl)
        self.samples = commands, ctrl
        self.cursor = 0

    def advance(self, world, entity, cache):
        if self.samples is not None:
            commands, ctrl = self.samples
            cache[:] = commands[self.cursor]
            world._sim.set_ramp_controls(None, self.addresses, ctrl[self.cursor])
            self.cursor += 1
            self.step += 1
            if self.cursor == len(ctrl):
                self.samples = None
            return
        active = self.step < self.length
        if not active.any():
            return
        self.step += active
        # Match the generic setter path: interpolate using a float64 ratio,
        # round to canonical float32, then apply the signed transmission.
        values = self.start + (self.target - self.start) * (self.step / self.length)
        values = np.where(self.step == self.length, self.target, values)
        np.copyto(cache, values, where=active)
        world._sim.set_ramp_controls(active, self.addresses, cache * self.scales)


class MujocoWorld(FamilyWorldMixin, ClassicGL, SimWorld, Renderer):
    family_name = "mujoco"
    capabilities = BACKEND.physics.capabilities
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        if scene is not None:
            validate_scene_scales(scene, "mujoco")
        self._render_only = scene is None
        self._sim = None
        if self._render_only:
            Renderer.__init__(self, num_envs=num_envs, device=device)
            return
        super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        self.world_subtimestep, self._substeps, self._physics_options = physics_options(
            scene, self.options, BACKEND, legacy_integer_keys=frozenset({"iterations", "substeps"}))
        self.world_timestep = self.world_subtimestep * self._substeps
        self._threads = self.options.get("threads", worker_count(num_envs))
        self._threads = min(self._threads, num_envs)
        self._choices = {}

    def env_ids(self, mask):
        return mask_ids(None if mask is None else to_numpy(mask), self.batch_size)

    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: frozenset[Role]) -> None:
        self._requested_speed = validate_build(scene, physics_assets) if "physics" in roles else {}
        require_callback_free(first_request(self._requested_speed), 'build capped world')
        self._close_gl(keep_egl=True)
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        self._host = None
        self.scene = scene
        self._spec = new_spec()
        self._add_cameras_lights(scene, sample)
        if self._render_only:
            self.split_slots = split_slot_assets(scene, physics_assets)
            self._synced, self._synced_rows = {}, np.zeros(self.batch_size, bool)
        else:
            apply_physics_options(self._spec.option, scene, self.world_subtimestep, self._physics_options,
                                         self.options.get("option", {}), BACKEND.name)
        self._parts, self._ordinary, self._slots, self._split_owner, self._visuals, self._static_backdrop = attach_entities(
            self._spec, scene, sample, physics_assets, visual_assets, roles, render_only=self._render_only,
            split_slots=self.split_slots, slot_modes={} if self._render_only else self.slot_modes, backend="mujoco", part_factory=_CpuPart,
            backdrop_geometry=self.render_plan.backdrop_geometry,
            record_option=lambda key, item: self._parity.add(item, scope=f"entity/{key}"))
        self._flexes = attach_flexes(self._spec, scene, physics_assets, self._ordinary, sample, "mujoco", self._render_only,
                                      render_gl="gl" in self.render_plan.lighting)
        if not self._render_only:
            configure_flex(self._spec, self._flexes, self.options)
        self._record_built_assets()
        if self._render_only:
            self.compile()

    def prepare(self, mask=None):
        # Full builds leave the spec uncompiled for native reload-stage2 nodes.
        # Masked builds have already applied the packed row-local values.
        if mask is None:
            self._build_properties = self._sampled_properties(self.sampled_scene())

    def compile(self) -> None:

        request = None
        if not self._render_only:
            request = first_request(self._requested_speed)
            require_callback_free(request, 'compile capped world')
            prepare_native_drives(self)
            prepare_tactile(self)
            for cup in self._suctions:
                cup._add_welds()
        m = self._spec.compile()
        require_plugin_free(m, request)
        self._host = m
        if not self._render_only:
            observe(self, mj, m.opt, "mujoco")
        for flex in self._flexes.values():
            flex.bind(m)
        if self._render_only:
            self._render_scratch = mj.MjData(m)
            mj.mj_forward(m, self._render_scratch)
        else:
            self._compile_physics(m)
        if "render" in self.roles:
            self._bind_render()
        self._cached = None

    def _compile_physics(self, m):
        # Set clamp/bias flags on the template before Batch takes its model copy.
        self._property_writers = BodyProperties.bind_writers(self)
        fields = bind_native_overrides(self, m)
        from .surface import enable_surfaces

        enable_surfaces(self, m, fields)
        self._sim = simulation_rows(m, self.batch_size, self._threads)
        self._sim.retain_solve = bool(self._suctions)
        self._parked = [()] * self.batch_size
        self._base_collision = {key: getattr(self._host, key).copy()
                                for key in ("geom_contype", "geom_conaffinity")}
        self._body_contacts = False
        self._checkpoint_ragged_contacts = False
        self._contact_valid = np.zeros(self.batch_size, bool)
        self._contact_dirty = np.zeros(self.batch_size, bool)
        self._dirty = np.ones(self.batch_size, bool)
        for part in self._parts.values():
            part.bind(m)
            if part.present:
                if part.ir.couplings:
                    part.eq_columns = part.coupling_ids(m)
                part.q_columns, part.v_columns = _span(part.q, ordered=False), _span(part.v, ordered=False)
                bids = np.asarray(part.index.native_body_ids, dtype=np.intp)
                native = bids >= 0
                part.has_virtual_bodies = not native.all()
                part.body_dest = _span(np.flatnonzero(native)) if part.has_virtual_bodies else slice(None)
                part.body_source = _span(bids[native], ordered=False)
            part.parked = np.zeros(self.batch_size, bool)
            base = entity_state_space(part.ir, self.batch_size, backend=self.backend, dtype=self.backend.float32,
                                      body_pose=True, coupling_active=True)
            part.values = {key: np.zeros(base[key].shape, base[key].dtype) for key in base.keys()}
        for cup in self._suctions:
            cup._bind_model(m)
        for surface in self._surface_velocities:
            surface._bind_model(self, m)
        from ._contact_pairs import CpuPairs

        self._pair_reader = CpuPairs(self) if self.scene.contact_pairs is not None else None
        self._speed_clamp = bind_velocity_clamp(self, m, self._requested_speed)
        sample = self.sampled_scene()
        self._choices = {name: sample.values[name]["choice"].copy().astype(np.int32) for name in self._slots}
        self._contacts = np.full((self.batch_size, m.nbody, 3), np.nan, np.float64)
        self._park_pairs = parked_pair_groups(m, (p for p in self._parts.values()
            if p.present and p.slot and self.slot_modes[p.slot] == "park"))
        self._base_pair_margin = m.pair_margin.copy()
        if self._park_pairs:
            fields.add("pair_margin")
        fields |= {"body_mass", "body_inertia", "geom_friction", "geom_solref", "geom_solimp"}
        if any(self.slot_modes[name] == "park" for name in self._slots):
            fields.update(self._base_collision)
        if self._suctions or any(flex.equalities for flex in self._flexes.values()):
            fields.add("eq_data")
        # A single live row mutates the host model itself. Cache its authored
        # bias before any node writes so rebinding cannot compound the load.
        self._servo_bias = m.actuator_biasprm[:, 0].copy() if getattr(self, "_needs_gravity_feedforward", False) else None
        if self._servo_bias is not None:
            fields.add("actuator_biasprm")
        self._checkpoint_fields = sorted(fields)
        self._checkpoint_sensors = {}
        self._native_sensor_rows = np.zeros(self.batch_size, bool)
        observed = ({"sensordata"} if m.nsensordata else set())
        derived = {row["kind"] for row in self.sensor_selections.values() if row["computed"] == "derived"}
        if "IMU" in derived:
            observed.update(("xpos", "xquat", "cvel", "subtree_com"))
        if "JointTorque" in derived:
            observed.add("qfrc_actuator")
        observed.update(self._joint_force_fields())
        self._native_sensor_data = {k: np.empty_like(self._sim.sensor_field(k)) for k in sorted(observed)}
        self._checkpoint = Checkpoint(self)
        self._build_state_spaces()
        self._apply_properties(getattr(self, "_build_properties", ()))
        apply_native_overrides(self, sample)
        self._refresh(self.env_ids(None))

    def _physics_build_evidence(self, full):
        items = super()._physics_build_evidence(full)
        if full and self._speed_clamp is not None:
            return (*items, *self._speed_clamp.decisions)
        return items

    def _build_state_spaces(self):
        xp = self.backend

        def make_space(part):
            return entity_state_space(None if part is None else part.ir, self.batch_size, backend=xp,
                                      dtype=xp.float32, body_pose=part is not None, coupling_active=True)

        def merge_bounds(parts):
            bounds = [entity_state_space(p.ir, self.batch_size)[f.JOINT_POS] for p in parts]
            return np.minimum.reduce([b.low for b in bounds]), np.maximum.reduce([b.high for b in bounds])

        spaces, self._index, _ = build_state_spaces(self, make_space, int_dtype=xp.int32, merge_bounds=merge_bounds)
        for name, flex in self._flexes.items():
            spaces[name] = deformable_state_space(flex.spec, flex.rest, self.batch_size, dtype=xp.float32)
        self._space = DictSpace(xp, spaces)

    @property
    def state_space(self):
        return self.overlay_controller_space(self._space)

    @property
    def index(self):
        # A shared-slot entry maps to the representative variant; native IDs of
        # other variants are available via the qualified ``slot/choice`` keys.
        return self._index

    @property
    def native(self):
        if self._host is None:
            return self._spec
        if self._render_only:
            return self._host, (self._render_scratch,)
        self._sim = self._sim.as_live()
        self._sim.retain_solve = bool(self._suctions)
        return self._host, self._sim.data

    @property
    def native_batch(self):
        """Mutable MuJoCo Batch (None in legacy MjData mode or with one row)."""
        return None if self._sim is None else self._sim.batch

    def native_model(self, row):
        """The effective row model; detached when native Batch is active."""
        if not 0 <= row < self.batch_size:
            raise IndexError(row)
        return self._sim.model_at(row)

    def native_snapshot(self, row):
        """Detached effective (MjModel, MjData) for one row without disabling Batch."""
        if not 0 <= row < self.batch_size:
            raise IndexError(row)
        return self._sim.native_snapshot(row)

    def _render_data(self, row):
        return self._render_scratch if self._render_only else self._sim.snapshot(row, render=True)

    def _part_at(self, entity, row):
        parts = self._entity_parts(entity)
        if entity not in self._slots:
            return parts[0]
        selected = self._choices[entity][row]
        return parts[selected] if selected >= 0 else None

    def _refresh(self, rows):
        ids = rows[self._dirty[rows]]
        if not len(ids):
            return
        sim = self._sim
        selected = _span(ids)
        qpos, qvel = sim.pack(selected, "qpos"), sim.pack(selected, "qvel")
        eq_active = None
        if sim.poses_current:
            xpos, xquat = sim.pack(selected, "xpos"), sim.pack(selected, "xquat")
        else:
            # Leave the last native constraint solution alone for Contact.
            mcpos, mcquat = sim.pack(selected, "mocap_pos"), sim.pack(selected, "mocap_quat")
        for part in self._parts.values():
            if not part.present:
                continue
            active, dest = slice(None), selected
            if part.slot:
                parked = part.parked[selected]
                if parked.any():
                    live = np.flatnonzero(~parked)
                    if not len(live):
                        continue
                    active, dest = _span(live), _span(ids[live])
            state = part.values
            if sim.poses_current:
                pose = np.concatenate((xpos[active, part.root], xquat[active, part.root]), axis=-1)
            elif part.fixed:
                pose = np.concatenate((mcpos[active, part.mocap], mcquat[active, part.mocap]), axis=-1)
            else:
                pose = qpos[active, part.qroot:part.qroot + 7]
            if part.ir.couplings:
                if eq_active is None:
                    eq_active = sim.pack(selected, "eq_active")
                state[f.COUPLING_ACTIVE][dest] = eq_active[_axes(active, part.eq_columns)]
            state[f.ROOT_POSE][dest] = pose
            if part.vroot >= 0:
                v = qvel[active, part.vroot:part.vroot + 6]
                state[f.ROOT_TWIST][dest, :3] = v[:, :3]
                state[f.ROOT_TWIST][dest, 3:] = rotate(pose[:, 3:], v[:, 3:], self.backend)
            # Native addresses need not follow canonical link/joint ordering.
            q = qpos[_axes(active, part.q_columns)]
            if part.q.size:
                state[f.JOINT_POS][dest], state[f.JOINT_VEL][dest] = q, qvel[_axes(active, part.v_columns)]
            if not sim.poses_current or part.has_virtual_bodies:
                state[f.BODY_POSE][dest] = body_poses_from_joints(part.ir, pose, q)
            if sim.poses_current:
                target = _axes(dest, part.body_dest)
                source = _axes(active, part.body_source)
                state[f.BODY_POSE][(*target, slice(0, 3))] = xpos[source]
                state[f.BODY_POSE][(*target, slice(3, 7))] = xquat[source]
        self._dirty[ids] = False

    def _enable_contacts(self):
        self._body_contacts = True

    def _contact_forces(self, row):
        forces = self._contacts[row]
        if not self._contact_valid[row]:
            return None
        if self._contact_dirty[row]:
            d = self._sim.snapshot(row)
            m = self._host if self.native_batch is not None else self._sim.model_at(row)
            forces.fill(0)
            force6 = np.zeros(6)
            for ci in range(d.ncon):
                contact = d.contact[ci]
                g1, g2 = contact.geom
                if (g1 < 0 and g2 < 0) or contact.efc_address < 0:
                    continue
                mj.mj_contactForce(m, d, ci, force6)
                force = contact.frame.reshape(3, 3).T @ force6[:3]
                if g1 >= 0:
                    forces[m.geom_bodyid[g1]] -= force
                if g2 >= 0:
                    forces[m.geom_bodyid[g2]] += force
            self._contact_dirty[row] = False
        return forces

    def state(self, mask: np.ndarray | None = None, *, include_native: bool = False) -> StateDict:
        if include_native:
            return {**self.state(mask), **self.native_state(mask)}
        if mask is None and self._cached is not None:
            return self.overlay_controller_state(self._cached)
        ids = self.env_ids(mask)
        self._refresh(ids)
        rows = _span(ids)
        state = {name: {k: arr[rows].copy() if isinstance(rows, slice) else arr[rows] for k, arr in part.values.items()}
                 for name, part in self._ordinary.items()}
        for name, parts in self._slots.items():
            choices = self._choices[name][ids]
            split = name in self.split_slots
            keys = (f.ROOT_POSE, f.ROOT_TWIST) if split else tuple(parts[0].values)
            if self.slot_specs[name].allow_empty:
                alias = {k: np.zeros_like(parts[0].values[k][ids]) for k in keys}
                set_empty_slot_pose(alias, parts[0].ir)
            else:
                alias = {k: np.empty_like(parts[0].values[k][ids]) for k in keys}
            state[name] = {f.SLOT_CHOICE: choices, **alias}
            for i, part in enumerate(parts):
                selected = choices == i
                for k in keys:
                    state[name][k][selected] = part.values[k][ids[selected]]
                if split:
                    state[part.entity] = {f.ACTIVE: selected, **{k: arr[ids] for k, arr in part.values.items()}}
        if self._flexes:
            qpos, qvel = (self._sim.pack(ids, "qpos"), self._sim.pack(ids, "qvel")) if len(ids) else (None, None)
            for name, flex in self._flexes.items():
                shape = (len(ids), len(flex.origin), 3)
                state[name] = {f.VERTEX_POS: (qpos[:, flex.q] + flex.origin).astype(np.float32) if len(ids) else np.empty(shape, np.float32),
                               f.VERTEX_VEL: qvel[:, flex.v].astype(np.float32) if len(ids) else np.empty(shape, np.float32)}
        for ent in state.values():
            for arr in ent.values():
                arr.flags.writeable = False
        if mask is None:
            self._cached = state
        return self.overlay_controller_state(state, mask)

    def _require_checkpoint(self):
        self._require_native_state()
        if self._host.nplugin or self._host.opt.enableflags & mj.mjtEnableBit.mjENBL_SLEEP:
            self._require_native_state("native checkpoints do not support plugins or sleeping")

    @property
    def native_state_space(self):
        self._require_checkpoint()
        return self._checkpoint.space(self._checkpoint_layout())

    def native_state(self, mask=None):
        self._require_checkpoint()
        ids = self.env_ids(mask)
        payload = self._checkpoint_layout()
        payload["integration"] = self._sim.integration_state(ids)
        payload["parameters"] = {k: self._sim.model_values(k, ids).copy() for k in payload["parameters"]}
        payload["contact_valid"] = self._contact_valid[ids]
        if self._checkpoint_ragged_contacts:
            for row in ids[self._contact_dirty[ids] & self._contact_valid[ids]]:
                self._contact_forces(row)
        payload["contact_force"] = payload["contact_force"][ids]
        payload["solved_sensors"] = {k: sensor()[ids] for k, sensor in self._checkpoint_sensors.items()}
        payload["sensor_inputs"] = {k: self.sensor_field(k)[ids] for k in self._native_sensor_data}
        for group in ("choices", "parked"):
            payload[group] = {k: v[ids] for k, v in payload[group].items()}
        groups = ("values", "controllers", "suctions") if self._suctions else ("values", "controllers")
        for group in groups:
            payload[group] = {k: {field: v[ids] for field, v in item.items()}
                              for k, item in payload[group].items()}
        return self._checkpoint.pack(payload)

    def _checkpoint_layout(self):
        size = mj.mj_stateSize(self._host, mj.mjtState.mjSTATE_INTEGRATION)
        park = [p for name, parts in self._slots.items() if self.slot_modes[name] == "park" for p in parts]
        return {
            "integration": np.broadcast_to(0., (self.batch_size, size)),
            "parameters": {k: np.broadcast_to(v, (self.batch_size, *v.shape))
                           for k in self._checkpoint_fields for v in (getattr(self._host, k),)},
            "choices": self._choices,
            "parked": {p.key: p.parked for p in park},
            "values": {p.key: p.values if p.slot else {key: v for key, v in p.values.items()
                                              if key in f.ACTUATOR_TARGET_FIELDS.values()} for p in self._parts.values()},
            "contact_valid": self._contact_valid,
            "contact_force": self._contacts if self._checkpoint_ragged_contacts else self._contacts[:, :0],
            "sensor_inputs": self._native_sensor_data,
            "solved_sensors": {k: s.saved for k, s in self._checkpoint_sensors.items()},
            "controllers": self.native_controller_arrays(),
            **({"suctions": {c.name: c._arrays for c in self._suctions}} if self._suctions else {}),
        }

    def write_native_state(self, fields, mask=None):
        self._require_checkpoint()
        ids = self.env_ids(mask)
        payload = self._checkpoint.validate(fields, len(ids), self._checkpoint_layout(), lambda value, _: to_numpy(value))
        for name, choice in payload["choices"].items():
            slot = self.slot_specs[name]
            if slot_choice_out_of_range(choice, len(slot.choices), allow_empty=slot.allow_empty).any():
                path = f"_native.mujoco.choices.{name}"
                raise NativeStateMismatch("index", f"{path}: checkpoint index out of range", path=path)
        commit = self.stage_native_controller_write(payload.pop("controllers"), mask)
        if not len(ids):
            return
        for cup in self._suctions:
            for key, value in payload["suctions"][cup.name].items():
                cup._arrays[key][ids] = value
        for k, v in payload["choices"].items():
            self._choices[k][ids] = v
        for k, v in payload["parked"].items():
            part = self._parts[k]
            part.parked[ids] = v
        for k, values in payload["values"].items():
            for field, value in values.items():
                self._parts[k].values[field][ids] = value
        for i, row in enumerate(ids):
            self._parked[row] = tuple(self._parts[k] for k, parked in payload["parked"].items() if parked[i])
        # These model inputs affect derived constants. Contact/actuator
        # coefficient-only restores do not need that pass.
        set_const_fields = CONSTANT_FIELDS | {"geom_contype", "geom_conaffinity", "eq_data"}
        constants = np.zeros(len(ids), dtype=bool)
        for k, v in payload["parameters"].items():
            changed = (self._sim.model_values(k, ids) != v).any(axis=tuple(range(1, v.ndim)))
            if changed.any():
                self._sim.set_model_field(k, ids[changed], (), v[changed])
                if k in set_const_fields:
                    constants |= changed
        self._sim.set_const(ids[constants])
        self._sim.set_integration_state(ids, payload["integration"])
        # Checkpoints store the effective command, not an in-flight ramp.
        for name, ramp in (self._target_ramps or {}).items():
            ramp.reset(ids, self._position_target_cache(name)[ids])
        self._dirty[ids] = True
        if self._pair_reader is not None:
            self._pair_reader.invalidate(ids)
        self._contact_valid[ids] = payload["contact_valid"]
        if self._checkpoint_ragged_contacts:
            self._contacts[ids] = payload["contact_force"]
        self._contact_dirty[ids] = False
        for name, data in payload["sensor_inputs"].items():
            self._native_sensor_data[name][ids] = data
        for name, data in payload["solved_sensors"].items():
            self._checkpoint_sensors[name].saved[ids] = data
        self._native_sensor_rows[ids] = True
        self._cached = None
        commit()

    def write_state(self, fields: StateDict, mask: np.ndarray | None = None) -> None:
        """Scatter ordinary patches in bulk; slot changes carry row-local state and parking."""
        if f.NATIVE in fields:
            self.write_native_state({f.NATIVE: fields[f.NATIVE]}, mask)
            return
        fields, commit_controller = self.stage_controller_write(fields, mask)
        if not fields:
            commit_controller()
            return
        ids = self.env_ids(mask)
        patches = self._validate_patch(fields, len(ids))
        self.complete_slot_writes(fields, patches, ids, mask)
        choices = self._resolve_choices(patches, ids)
        self._check_fixed_twist(patches, choices)
        for cup in self._suctions:
            cup._release_writes(fields, ids)
        if not patches or not len(ids):
            return
        if patches.keys() <= (self._ordinary.keys() | self._flexes.keys()):
            self._write_dense(ids, patches)
        else:
            self._write_slots(ids, patches, choices)
        if self._target_ramps:
            for name, ramp in self._target_ramps.items():
                if f.ACTUATOR_TARGET_POS in patches.get(name, {}):
                    ramp.reset(ids, self._position_target_cache(name)[ids])
        commit_controller()

    def _validate_patch(self, fields, n):
        patches = {}
        for name, update in fields.items():
            space = self._space[name]
            writes = patches[name] = {}
            for k, value in update.items():
                arr = to_numpy(value)
                leaf = space[k]
                if arr.shape != (n, *leaf.shape[1:]):
                    raise ValueError(f"mujoco: wrong shape for {name}.{k}: {arr.shape}")
                if k == f.SLOT_CHOICE and (arr.dtype.kind not in "iu" or np.any(slot_choice_out_of_range(
                        arr, len(self._slots[name]), allow_empty=self.slot_specs[name].allow_empty))):
                    raise ValueError(f"mujoco: invalid choice for {name!r}")
                if k in (f.ACTIVE, f.COUPLING_ACTIVE) and arr.dtype != np.bool_:
                    raise ValueError(f"mujoco: {name}.{k} must be boolean")
                if k in f.OPTIONAL_FIELDS:
                    continue  # body poses are derived, never an independent state variable
                arr = np.array(arr, dtype=leaf.dtype, copy=True)
                if not np.isfinite(arr).all():
                    raise ValueError(f"mujoco: nonfinite {name}.{k}")
                ranges = [slice(3, 7)] if k == f.ROOT_POSE else []
                if k == f.JOINT_POS:
                    ir = self.asset_ir(name)
                    ranges.extend(quaternion_slices(ir))
                for coords in ranges:
                    norm = np.linalg.norm(arr[:, coords], axis=1)
                    if np.any(norm == 0):
                        raise ValueError(f"mujoco: zero quaternion for {name}.{k}")
                    arr[:, coords] /= norm[:, None]
                writes[k] = arr
        return patches

    def _resolve_choices(self, patches, ids):
        choices = {}
        for name, parts in self._slots.items():
            chosen = patches.get(name, {}).get(f.SLOT_CHOICE)
            active_patches = [(i, patches.get(p.entity, {}).get(f.ACTIVE)) for i, p in enumerate(parts)
                              if name in self.split_slots]
            if chosen is None:
                chosen = self._choices[name][ids].copy()
                chosen = assign_active_choices(chosen, active_patches, assign=assign_choice_in_place)
            for i, flag in active_patches:
                if flag is not None and np.any(flag != (chosen == i)):
                    raise ValueError(f"mujoco: {name!r} must have exactly one active choice per environment")
            if self.slot_modes[name] == "reload" and np.any(chosen != self._choices[name][ids]):
                raise ValueError(f"mujoco: slot {name!r} requires a full reload to change choices")
            choices[name] = chosen
        return choices

    def _check_fixed_twist(self, patches, choices):
        def check_twist(part, values, selected):
            if part.fixed and f.ROOT_TWIST in values and np.any(values[f.ROOT_TWIST][selected]):
                raise ValueError(f"mujoco: cannot set nonzero twist on fixed root {part.key!r}")

        for name, part in self._ordinary.items():
            check_twist(part, patches.get(name, {}), slice(None))
        for name, parts in self._slots.items():
            for i, part in enumerate(parts):
                check_twist(part, patches.get(name, {}), choices[name] == i)
                if name in self.split_slots:
                    check_twist(part, patches.get(part.entity, {}), slice(None))

    def _write_slots(self, ids, patches, choices):
        self._refresh(ids)
        for ri, row in enumerate(ids):
            changed = []
            for name, part in self._ordinary.items():
                if patches.get(name):
                    self._write_part(part, row, {k: arr[ri] for k, arr in patches[name].items()})
                    changed.append(part)
            for name, parts in self._slots.items():
                if name not in patches and not any(p.entity in patches for p in parts):
                    continue
                new = choices[name][ri]
                alias = {k: arr[ri] for k, arr in patches.get(name, {}).items() if k != f.SLOT_CHOICE}
                split = name in self.split_slots
                self._choices[name][row] = new
                for i, part in enumerate(parts):
                    values = ({k: arr[ri] for k, arr in patches.get(part.entity, {}).items() if k != f.ACTIVE}
                              if split else {})
                    if i == new:
                        values.update(alias)
                    self._write_part(part, row, values, park=i != new)
                    changed.append(part)
            for name, flex in self._flexes.items():
                update = patches.get(name, {})
                if f.VERTEX_POS in update:
                    self._sim.field(row, "qpos")[flex.q] = update[f.VERTEX_POS][ri] - flex.origin
                if f.VERTEX_VEL in update:
                    self._sim.field(row, "qvel")[flex.v] = update[f.VERTEX_VEL][ri]
            self._sim.field(row, "qacc_warmstart")[:] = 0
            # Publish FK of inactive variants in their logical, not parked, coordinates.
            for part in changed:
                if part.parked[row]:
                    q = part.values.get(f.JOINT_POS)
                    part.values[f.BODY_POSE][row] = body_poses_from_joints(
                        part.ir, part.values[f.ROOT_POSE][row:row+1], None if q is None else q[row:row+1])[0]
        self._update_park_models(ids)
        self._sim.forward(ids)
        self._dirty[ids] = True
        self._native_sensor_rows[ids] = False
        self._contact_valid[ids] = False
        if self._pair_reader is not None:
            self._pair_reader.invalidate(ids)
        self._cached = None

    def _write_dense(self, rows, patches):
        sim = self._sim
        if any(f.ROOT_POSE in patch or f.ROOT_TWIST in patch for patch in patches.values()):
            self._refresh(rows)
        for name, patch in patches.items():
            if name in self._flexes:
                flex = self._flexes[name]
                if f.VERTEX_POS in patch:
                    sim.set_data_field(rows, "qpos", (flex.q.ravel(),),
                                       (patch[f.VERTEX_POS] - flex.origin).reshape(len(rows), -1))
                if f.VERTEX_VEL in patch:
                    sim.set_data_field(rows, "qvel", (flex.v.ravel(),), patch[f.VERTEX_VEL].reshape(len(rows), -1))
                continue
            part = self._ordinary[name]
            for key, value in patch.items():
                part.values[key][rows] = value
            if f.ROOT_POSE in patch:
                pose = patch[f.ROOT_POSE]
                if part.fixed:
                    sim.set_data_field(rows, "mocap_pos", (part.mocap,), pose[:, :3])
                    sim.set_data_field(rows, "mocap_quat", (part.mocap,), pose[:, 3:])
                else:
                    sim.set_data_field(rows, "qpos", (slice(part.qroot, part.qroot + 7),), pose)
            if not part.fixed and (f.ROOT_TWIST in patch or f.ROOT_POSE in patch):
                twist = part.values[f.ROOT_TWIST][rows]
                quat = part.values[f.ROOT_POSE][rows, 3:] * (1, -1, -1, -1)
                sim.set_data_field(rows, "qvel", (slice(part.vroot, part.vroot + 6),),
                                   np.concatenate((twist[:, :3], rotate(quat, twist[:, 3:], self.backend)), axis=1))
            if f.COUPLING_ACTIVE in patch:
                sim.set_data_field(rows, "eq_active", (part.eq_columns,), patch[f.COUPLING_ACTIVE])
            if f.JOINT_POS in patch:
                sim.set_data_field(rows, "qpos", (part.q_columns,), patch[f.JOINT_POS])
            if f.JOINT_VEL in patch:
                sim.set_data_field(rows, "qvel", (part.v_columns,), patch[f.JOINT_VEL])
            for i, (addr, (_, scale)) in enumerate(zip(part.control_addresses, part.control)):
                key = f.ACTUATOR_TARGET_FIELDS[part.ir.actuators[i].command_kind]
                if key in patch:
                    sim.set_data_field(rows, "ctrl", (addr,), scale * patch[key][:, i])
        sim.set_data_field(rows, "qacc_warmstart", (), 0)
        sim.forward(rows)
        self._dirty[rows] = True
        self._native_sensor_rows[rows] = False
        self._contact_valid[rows] = False
        if self._pair_reader is not None:
            self._pair_reader.invalidate(rows)
        self._cached = None

    def bind_deformable_attachments(self, mask=None):
        ids = self.env_ids(mask)
        state = self.state(mask)
        for name, flex in self._flexes.items():
            for vertex, entity, link, eq in flex.equalities:
                part = self._ordinary[entity]
                pose = state[entity][f.BODY_POSE][:, part.index.body_names.index(link)]
                delta = state[name][f.VERTEX_POS][:, vertex] - pose[:, :3]
                local = rotate(pose[:, 3:] * (1, -1, -1, -1), delta, self.backend)
                index = (eq, slice(3, 6))
                changed = (np.abs(self._sim.model_values("eq_data", ids, *index) - local) > 1e-7).any(axis=1)
                self._sim.set_model_field("eq_data", ids[changed], index, local[changed])
        self._sim.forward(ids)

    def _write_part(self, part, row, values, park=False):
        state = part.values
        for k, arr in values.items():
            state[k][row] = arr
        part.parked[row] = park
        if not part.present:
            return
        pose = self.slot_parking_pose(part.slot, part.choice, 1)[0] if park else state[f.ROOT_POSE][row]
        sim = self._sim
        if part.mocap >= 0:
            sim.field(row, "mocap_pos")[part.mocap], sim.field(row, "mocap_quat")[part.mocap] = pose[:3], pose[3:]
        else:
            twist = state[f.ROOT_TWIST][row]
            sim.field(row, "qpos")[part.qroot:part.qroot+7] = pose
            sim.field(row, "qvel")[part.vroot:part.vroot+6] = 0 if park else np.r_[twist[:3], rotation(pose[3:]).T @ twist[3:]]
        if len(part.q):
            if part.ir.couplings:
                sim.field(row, "eq_active")[part.eq_columns] = state[f.COUPLING_ACTIVE][row]
            sim.field(row, "qpos")[part.q] = state[f.JOINT_POS][row]
            sim.field(row, "qvel")[part.v] = 0 if park else state[f.JOINT_VEL][row]
        for i, (addr, (_, scale)) in enumerate(zip(part.control_addresses, part.control)):
            sim.field(row, "ctrl")[addr] = 0 if park else scale * state[f.ACTUATOR_TARGET_FIELDS[part.ir.actuators[i].command_kind]][row, i]

    def park_slot_choice(self, slot, choice, pose, mask):
        part = self._slots[slot][choice]
        # The slot write already parks inactive rows; core passes the same pose.
        for row in self.env_ids(mask):
            self._write_part(part, row, {}, park=True)
        self._update_park_models(self.env_ids(mask))

    def _update_park_models(self, rows):
        parts = [p for variants in self._slots.values() for p in variants if p.present]
        if not parts:
            return
        old = [self._parked[row] for row in rows]
        constants = np.zeros(len(rows), dtype=bool)
        for part in parts:
            parked = part.parked[rows]
            changed = np.fromiter((any(p is part for p in prior) for prior in old), bool, len(rows)) != parked
            if not changed.any() or not len(part.gids):
                continue
            for name in ("geom_contype", "geom_conaffinity"):
                values = np.where(parked[changed, None], 0, self._base_collision[name][part.gids])
                self._sim.set_model_field(name, rows[changed], (part.gids,), values)
            constants |= changed
        if self._park_pairs and constants.any():
            changed_rows = rows[constants]
            for owners, ids in self._park_pairs:
                parked = np.logical_or.reduce([self._parts[k].parked[changed_rows] for k in owners])
                margin = np.where(parked[:, None], PARKED_PAIR_MARGIN, self._base_pair_margin[ids])
                self._sim.set_model_field("pair_margin", changed_rows, (ids,), margin)
        self._sim.set_const(rows[constants])
        for row in rows:
            self._parked[row] = tuple(p for p in parts if p.parked[row])

    def bind_gravity_feedforward(self, entity, ids):
        from ._actuator_actions import bind_gravity_feedforward

        return bind_gravity_feedforward(self, entity, ids)

    def bind_actuator_actions(self, entity, kind, names):
        from ._actuator_actions import bind

        return tuple(row.report for row in bind(self, entity, kind, names))

    def set_named_actuator_targets(self, entity, kind, names, values, mask=None):
        from ._actuator_actions import write

        write(self, entity, kind, tuple(names), values, mask)

    def _make_position_ramp(self, entity, cache):
        return _CpuRamps(cache, self._ordinary[entity])

    def _position_target_cache(self, entity):
        return self._ordinary[entity].values[f.ACTUATOR_TARGET_POS]

    def coupling_active(self, entity, follower, *, mask=None):
        col = self._coupling_column(entity, follower)
        return self.state(mask)[entity][f.COUPLING_ACTIVE][:, col].copy()

    def set_coupling_active(self, entity, follower, active, *, mask=None):
        col = self._coupling_column(entity, follower)
        ids = self.env_ids(mask)
        active = to_numpy(active)
        if active.shape != (len(ids),) or active.dtype != np.bool_:
            raise ValueError("coupling_active requires one bool per selected environment")
        for p in self._entity_parts(entity):
            selected = self._choices[entity][ids] == p.choice if entity in self._slots else slice(None)
            rows = ids[selected]
            p.values[f.COUPLING_ACTIVE][rows, col] = active[selected]
            if p.present and len(rows):
                self._sim.set_data_field(rows, "eq_active", (int(p.eq_columns[col]),), active[selected])
        self._cached = None

    def set_actuator_targets(self, entity: str, kind: ActuatorTargetKind, values: np.ndarray,
                             actuator_ids: Sequence[int] | None = None, mask: np.ndarray | None = None) -> None:
        ids = self.env_ids(mask)
        ir = self.asset_ir(entity)
        targets = resolve_actuator_ids(ir, entity, kind, actuator_ids, BACKEND.name)
        values = to_numpy(values).astype(np.float32, copy=False)
        if values.shape != (len(ids), len(targets)) or not np.isfinite(values).all():
            raise ValueError("mujoco: target shape must match selected environments and actuators, with finite values")
        if targets and len(ids):
            if (kind == 'position' and self._target_schedule is None
                    and self._target_ramps and entity in self._target_ramps):
                self._target_ramps[entity].reset(np.ix_(ids, targets), values)
            parts = self._entity_parts(entity)
            for part in parts:
                selected = self._choices[entity][ids] == part.choice if entity in self._slots else np.ones(len(ids), bool)
                rows, packed = ids[selected], values[selected]
                part.values[f.ACTUATOR_TARGET_FIELDS[kind]][np.ix_(rows, targets)] = packed
                if part.present:
                    active = ~part.parked[rows]
                    addresses = [part.control_addresses[j] for j in targets]
                    scales = np.asarray([part.control[j][1] for j in targets])
                    self._sim.set_controls(rows[active], addresses, packed[active] * scales)
            self._cached = None

    def reset_envs(self, mask: np.ndarray | None = None) -> None:
        ids = self.env_ids(mask)
        self._sim.reset(ids)
        self._native_sensor_rows[ids] = False
        self._contact_valid[ids] = False
        if self._pair_reader is not None:
            self._pair_reader.invalidate(ids)
        self._cached = None

    def sensor_field(self, key: str) -> np.ndarray:
        if (self._speed_clamp is not None and not self._sim.poses_current
                and key in {"sensordata", "xpos", "xquat", "cvel", "subtree_com"}):
            # Kinematic fields need no collision/force/sensor callbacks.
            # General native sensor refresh needs guarded POS/VEL stages on
            # scratch; acceleration channels still carry the last solve.
            sensors = key == "sensordata"
            if sensors:
                require_callback_free(self._speed_clamp.request, 'refresh capped sensor telemetry')
            native = np.stack([getattr(self._sim.kinematic_snapshot(row, sensors=sensors), key).copy()
                               for row in range(self.batch_size)])
        else:
            native = self._sim.sensor_field(key)
        if key in self._native_sensor_data and self._native_sensor_rows.any():
            native = native.copy()
            native[self._native_sensor_rows] = self._native_sensor_data[key][self._native_sensor_rows]
        return native

    bind_mount_wrench_reader = wrench
    bind_tactile_reader = tactile
    bind_cloth_contact_reader = cloth_contact

    def _can_fold(self):
        return (self._target_schedule is None and self._speed_clamp is None and not any(self._parked)
                and not (self._pair_reader is not None and self._pair_reader.spec.union)
                and not self._host.nplugin and not any(get() is not None for get in (
                    mj.get_mjcb_act_bias, mj.get_mjcb_act_dyn, mj.get_mjcb_act_gain, mj.get_mjcb_control,
                    mj.get_mjcb_passive, mj.get_mjcb_sensor, mj.get_mjcb_time, mj.get_mjcb_contactfilter,
                    mj.get_mju_user_warning, mj.get_mju_user_malloc, mj.get_mju_user_free)))

    def step(self):
        ticks = self._fold_ticks()
        if not ticks:
            return self.world_timestep
        schedule = self._target_schedule
        self._staging_ticks = 0
        if schedule is not None:
            schedule.apply(self, schedule.tick)
        clamp = self._speed_clamp
        if clamp is not None:
            require_callback_free(clamp.request, 'step capped world')
        self._native_sensor_rows.fill(False)
        pairs = self._pair_reader
        if self._suctions:
            self._begin_suction()
        if any(self._parked) or (self._substeps > 1 and pairs is not None and pairs.spec.union):
            # Parked parts are independent collision-free subtrees. Put them
            # back into their frozen state after each solver substep.
            for _ in range(self._substeps):
                if clamp is None:
                    self._sim.step(1, contacts=self._body_contacts or pairs is not None or bool(self._suctions))
                else:
                    self._sim.step_clamped(1, clamp)
                if pairs is not None:
                    pairs.accumulate(self)
                for row, parts in enumerate(self._parked):
                    for p in parts:
                        self._write_part(p, row, {}, park=True)
        else:
            if clamp is not None:
                self._sim.step_clamped(self._substeps, clamp)
            else:
                self._sim.step(ticks * self._substeps, contacts=self._body_contacts or pairs is not None or bool(self._suctions))
            if pairs is not None:
                pairs.accumulate(self)
        if self._suctions:
            self._end_suction(ticks)
        if self._body_contacts:
            self._contact_valid.fill(True)
            self._contact_dirty.fill(True)
        self._dirty.fill(True)
        self._cached = None
        if schedule is not None:
            self._finish_target_tick(schedule)
        return self.world_timestep

    def _sampled_properties(self, sample):
        return [(part, prop, values, sample.env_ids) for part, prop, values in
                iter_sampled_properties(self, sample, part_order=True)]

    def _apply_properties(self, properties):
        for part, prop, values, rows in properties:
            object_property(self, part, prop, values, rows)

    def apply_reset_sample(self, sample: SceneSample, mask: np.ndarray | None = None) -> None:
        self._apply_properties(self._sampled_properties(sample))
        apply_native_overrides(self, sample)
        self.update_scene(sample, mask)

    def close(self) -> None:
        self._close_gl()
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        if not self._render_only:
            super().close()
