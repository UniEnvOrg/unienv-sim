"""Batched CPU MuJoCo world, sharing an MjModel and owning one MjData per row."""

import numpy as np

from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.scene.sample import _mask_ids
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import _rotate, body_poses_from_joints
from unienv_sim.state.layout import joint_slices, split_slot_assets
from unienv_sim.state.spaces import deformable_state_space, entity_state_space
from unienv_sim.viz.api import _numpy
from unienv_sim.world import EntityIndex, Renderer, SimWorld

from . import _native_options
from ._checkpoint import Checkpoint
from ._flex import attach_flexes, configure_flex_integrator
from .batched import SimulationBatch, worker_count
from .model import mj
from .render import ClassicGL, rotation
from ._scene import attach_entities
from ._scale import check_built_scale, validate_scene_scales
from .spec import BACKEND

_TARGET = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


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


class MujocoWorld(ClassicGL, SimWorld, Renderer):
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
        unknown = self.options.keys() - {"option", "timestep", "substeps", "iterations", "integrator", "threads", "cone", "impratio", "render_gpu"}
        if unknown:
            raise ValueError(f"mujoco: unknown physics options {sorted(unknown)}")
        step = self.options.get("timestep", scene.control_dt / max(1, round(scene.control_dt / .002)))
        n = self.options.get("substeps", 1)
        if not np.isfinite(step) or step <= 0 or not isinstance(n, int) or n <= 0:
            raise ValueError("mujoco: positive finite timestep and positive integer substeps required")
        self.world_subtimestep, self.world_timestep = float(step), float(step) * n
        self._substeps = n
        self._threads = self.options.get("threads", worker_count(num_envs))
        if type(self._threads) is not int or self._threads < 1:
            raise ValueError("mujoco: threads must be a positive integer")
        self._threads = min(self._threads, num_envs)
        self._choices = {}

    def _ids(self, mask):
        return _mask_ids(None if mask is None else _numpy(mask), self.batch_size)

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._close_gl(keep_egl=True)
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        self._model = None
        self.roles = roles
        self.scene = scene
        self._spec = mj.MjSpec()
        self._spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
        self._spec.compiler.alignfree = False
        self._spec.compiler.fusestatic = False
        self._spec.copy_during_attach = True
        self._add_cameras_lights(scene, sample)
        if self._render_only:
            self.split_slots = split_slot_assets(scene, physics_assets)
            self._synced, self._synced_rows = {}, np.zeros(self.batch_size, bool)
        else:
            self._spec.option.timestep = self.world_subtimestep
            self._spec.option.gravity = scene.physics.gravity
            if "cone" in self.options:
                cone = str(self.options["cone"]).upper()
                if cone not in {"PYRAMIDAL", "ELLIPTIC"}:
                    raise ValueError(f"mujoco: unknown friction cone {cone!r}")
                self._spec.option.cone = mj.mjtCone.__members__["mjCONE_" + cone]
            if "impratio" in self.options:
                ratio = float(self.options["impratio"])
                if not np.isfinite(ratio) or ratio <= 0:
                    raise ValueError("mujoco: impratio must be positive and finite")
                self._spec.option.impratio = ratio
            if "iterations" in self.options:
                it = self.options["iterations"]
                if not isinstance(it, int) or it < 1:
                    raise ValueError("mujoco: iterations must be a positive integer")
                self._spec.option.iterations = it
            self._spec.option.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
            if "integrator" in self.options:
                try:
                    self._spec.option.integrator = mj.mjtIntegrator.__members__["mjINT_" + self.options["integrator"].upper()]
                except KeyError as exc:
                    raise ValueError(f"mujoco: unknown integrator {self.options['integrator']!r}") from exc
            _native_options.apply(mj, self._spec.option, self.options.get("option", {}), "mujoco")
        self._parts, self._ordinary, self._slots, self._split_owner, self._visuals, self._static_backdrop = attach_entities(
            self._spec, scene, sample, physics_assets, visual_assets, roles, render_only=self._render_only,
            split_slots=self.split_slots, slot_modes={} if self._render_only else self.slot_modes, backend="mujoco",
            backdrop_geometry=getattr(self, "_backdrop_geometry", None))
        self._flexes = attach_flexes(self._spec, scene, physics_assets, self._ordinary, sample, "mujoco", self._render_only)
        if self._flexes and not self._render_only:
            _native_options.configure_flex(self._spec, self._flexes, self.options.get("option", {}), self.options, configure_flex_integrator)
        self._built_asset_scales = {key: part.scale for key, part in self._parts.items() if part.scale != 1.}
        self._built_asset_irs = {key: self._parts[key].ir for key in self._built_asset_scales}
        if self._render_only:
            self.compile()

    def prepare(self, mask=None):
        # Full builds leave the spec uncompiled for native reload-stage2 nodes.
        # Masked builds have already applied the packed row-local values.
        if mask is None:
            self._build_properties = self._sampled_properties(self.sampled_scene())

    def compile(self):
        from ._overrides import apply_native_overrides, bind_native_overrides, prepare_native_drives

        if not self._render_only:
            from ._tactile import prepare

            prepare_native_drives(self)
            prepare(self)
        self._model = m = self._spec.compile()
        if not self._render_only:
            _native_options.observe(self, mj, m.opt, "mujoco")
        for flex in self._flexes.values():
            flex.bind(m)
        if self._render_only:
            self._render_scratch = mj.MjData(m)
            mj.mj_forward(m, self._render_scratch)
        else:
            # Set clamp/bias flags on the template before Batch takes its model copy.
            fields = bind_native_overrides(self, m)
            self._sim = SimulationBatch(m, self.batch_size, self._threads)
            self._parked = [()] * self.batch_size
            self._base_collision = {key: getattr(self._model, key).copy()
                                    for key in ("geom_contype", "geom_conaffinity")}
            self._body_contacts = False
            self._contact_valid = np.zeros(self.batch_size, bool)
            self._contact_dirty = np.zeros(self.batch_size, bool)
            self._dirty = np.ones(self.batch_size, bool)
            for part in self._parts.values():
                if part.present:
                    part.bind(m)
                else:
                    part.index = EntityIndex(tuple(j.name for j in part.ir.movable_joints),
                        tuple(link.name for link in part.ir.links), (-1,) * len(part.ir.movable_joints),
                        (-1,) * len(part.ir.links))
                if part.present:
                    part.q_columns, part.v_columns = _span(part.q, ordered=False), _span(part.v, ordered=False)
                    bids = np.asarray(part.index.native_body_ids, dtype=np.intp)
                    native = bids >= 0
                    part.has_virtual_bodies = not native.all()
                    part.body_dest = _span(np.flatnonzero(native)) if part.has_virtual_bodies else slice(None)
                    part.body_source = _span(bids[native], ordered=False)
                part.parked = np.zeros(self.batch_size, bool)
                base = entity_state_space(part.ir, self.batch_size, backend=self.backend, dtype=self.backend.float32,
                                          body_pose=True)
                part.values = {key: np.zeros(base[key].shape, base[key].dtype) for key in base.keys()}
            sample = self.sampled_scene()
            self._choices = {name: sample.values[name]["choice"].copy().astype(np.int32) for name in self._slots}
            self._contacts = np.full((self.batch_size, m.nbody, 3), np.nan, np.float64)
            for parts in self._slots.values():
                for part in parts:
                    if self.slot_modes[part.slot] != "park":
                        continue
                    if np.isin(m.pair_geom1, part.gids).any() or np.isin(m.pair_geom2, part.gids).any():
                        raise ValueError(f"mujoco: explicit contact pairs are not supported for park-mode slot {part.slot!r}")
            self._checkpoint_fields = sorted(fields | {"body_mass", "body_inertia", "geom_friction", "geom_solref",
                                                      "eq_data", "geom_contype", "geom_conaffinity"})
            self._checkpoint = Checkpoint("mujoco")
            self._build_state_spaces()
            self._apply_properties(getattr(self, "_build_properties", ()))
            apply_native_overrides(self, sample)
            self._refresh(self._ids(None))
        if "render" in self.roles:
            self._bind_render()
        self._cached = None

    def _build_state_spaces(self):
        xp = self.backend
        spaces, self._index = {}, {}

        def build(name, part):
            space = entity_state_space(None if part is None else part.ir, self.batch_size, backend=xp,
                                       dtype=xp.float32, body_pose=part is not None)
            spaces[name] = space
            self._index[name] = EntityIndex((), (), (), ()) if part is None else part.index
            return space

        for name, part in self._ordinary.items():
            build(name, part)
        for name, parts in self._slots.items():
            split = name in self.split_slots
            space = build(name, None if split else next(p for p in parts if p.present))
            space[f.SLOT_CHOICE] = BoxSpace(xp, low=0, high=len(parts)-1, shape=(self.batch_size,), dtype=xp.int32,
                metadata=metadata("slot_choice", choices=[obj.name for obj in self._slots_by_name[name].choices]))
            self._index.update({part.key: part.index for part in parts})
            if split:
                for part in parts:
                    build(part.entity, part)[f.ACTIVE] = BinarySpace(xp, (self.batch_size,), metadata=metadata("active"))
            elif f.JOINT_POS in space.keys() and len(parts) > 1:
                bounds = [entity_state_space(part.ir, self.batch_size)[f.JOINT_POS] for part in parts]
                old = space[f.JOINT_POS]
                space[f.JOINT_POS] = BoxSpace(xp, low=np.minimum.reduce([b.low for b in bounds]),
                    high=np.maximum.reduce([b.high for b in bounds]), shape=old.shape, dtype=old.dtype, metadata=old.metadata)
        for name, flex in self._flexes.items():
            spaces[name] = deformable_state_space(flex.spec, flex.rest, self.batch_size, dtype=xp.float32)
        self._space = DictSpace(xp, spaces)

    @property
    def state_space(self):
        return self._with_controller_space(self._space)

    @property
    def index(self):
        # A shared-slot entry maps to the representative variant; native IDs of
        # other variants are available via the qualified ``slot/choice`` keys.
        return self._index

    @property
    def native(self):
        if self._model is None:
            return self._spec
        if self._render_only:
            return self._model, (self._render_scratch,)
        return self._model, self._sim.native_data()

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

    def _entity_parts(self, entity):
        if entity in self._parts:
            return (self._parts[entity],)
        if entity in self._slots:
            return self._slots[entity]
        slot, choice = self._split_owner[entity]
        return (self._slots[slot][choice],)

    def _part_at(self, entity, row):
        parts = self._entity_parts(entity)
        return parts[self._choices[entity][row]] if len(parts) > 1 else parts[0]

    def _refresh(self, rows):
        ids = rows[self._dirty[rows]]
        if not len(ids):
            return
        sim = self._sim
        selected = _span(ids)
        qpos, qvel = sim.pack(selected, "qpos"), sim.pack(selected, "qvel")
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
            state[f.ROOT_POSE][dest] = pose
            if part.vroot >= 0:
                v = qvel[active, part.vroot:part.vroot + 6]
                state[f.ROOT_TWIST][dest, :3] = v[:, :3]
                state[f.ROOT_TWIST][dest, 3:] = _rotate(pose[:, 3:], v[:, 3:], self.backend)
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
            m = self._model if self.native_batch is not None else self._sim.model_at(row)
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

    def state(self, mask=None, *, include_native=False):
        if include_native:
            ids = self._ids(mask)
            if self._model.nplugin or self._model.opt.enableflags & mj.mjtEnableBit.mjENBL_SLEEP:
                raise ValueError("mujoco: native checkpoints do not support plugins or sleeping")
            state = self.state(mask)
            payload = self._checkpoint_layout()
            payload["integration"] = self._sim.integration_state(ids)
            payload["parameters"] = {k: self._sim.model_values(k, ids).copy() for k in payload["parameters"]}
            for group in ("choices", "parked"):
                payload[group] = {k: v[ids] for k, v in payload[group].items()}
            payload["values"] = {k: {field: v[ids] for field, v in item.items()}
                                   for k, item in payload["values"].items()}
            return self._checkpoint.pack(state, payload, len(ids))
        if mask is None and self._cached is not None:
            return self._with_controller_state(self._cached)
        ids = self._ids(mask)
        self._refresh(ids)
        rows = _span(ids)
        state = {name: {k: arr[rows].copy() if isinstance(rows, slice) else arr[rows] for k, arr in part.values.items()}
                 for name, part in self._ordinary.items()}
        for name, parts in self._slots.items():
            choices = self._choices[name][ids]
            split = name in self.split_slots
            keys = (f.ROOT_POSE, f.ROOT_TWIST) if split else tuple(parts[0].values)
            state[name] = {f.SLOT_CHOICE: choices, **{k: np.empty_like(parts[0].values[k][ids]) for k in keys}}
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
        return self._with_controller_state(state, mask)

    def _checkpoint_layout(self):
        size = mj.mj_stateSize(self._model, mj.mjtState.mjSTATE_INTEGRATION)
        park = [p for name, parts in self._slots.items() if self.slot_modes[name] == "park" for p in parts]
        return {
            "integration": np.broadcast_to(0., (self.batch_size, size)),
            "parameters": {k: np.broadcast_to(v, (self.batch_size, *v.shape))
                           for k in self._checkpoint_fields for v in (getattr(self._model, k),)},
            "choices": self._choices,
            "parked": {p.key: p.parked for p in park},
            "values": {p.key: p.values for p in self._parts.values()},
        }

    def _restore_checkpoint(self, fields, mask):
        ids = self._ids(mask)
        payload = self._checkpoint.validate(fields, len(ids), self._checkpoint_layout(), _numpy)
        _, commit = self._stage_controller_write({k: v for k, v in fields.items() if k != f.NATIVE}, mask)
        if not len(ids):
            return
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
        from ._overrides import _CONSTANTS

        set_const_fields = _CONSTANTS | {"geom_contype", "geom_conaffinity", "eq_data"}
        constants = np.zeros(len(ids), dtype=bool)
        for k, v in payload["parameters"].items():
            changed = (self._sim.model_values(k, ids) != v).any(axis=tuple(range(1, v.ndim)))
            if changed.any():
                self._sim.set_model_field(k, ids[changed], (), v[changed])
                if k in set_const_fields:
                    constants |= changed
        self._sim.set_const(ids[constants])
        self._sim.set_integration_state(ids, payload["integration"])
        self._dirty[ids] = True
        self._contact_valid[ids] = False
        self._contact_dirty[ids] = True
        self._cached = None
        commit()

    def write_state(self, fields, mask=None):
        if f.NATIVE in fields:
            self._restore_checkpoint(fields, mask)
            return
        fields, commit_controller = self._stage_controller_write(fields, mask)
        if not fields:
            commit_controller()
            return
        ids = self._ids(mask)
        patches = {}
        for name, update in fields.items():
            space = self._space[name]
            writes = patches[name] = {}
            for k, value in update.items():
                arr = _numpy(value)
                leaf = space[k]
                if arr.shape != (len(ids), *leaf.shape[1:]):
                    raise ValueError(f"mujoco: wrong shape for {name}.{k}: {arr.shape}")
                if k == f.SLOT_CHOICE and (arr.dtype.kind not in "iu" or np.any((arr < 0) | (arr >= len(self._slots[name])))):
                    raise ValueError(f"mujoco: invalid choice for {name!r}")
                if k == f.ACTIVE and arr.dtype != np.bool_:
                    raise ValueError(f"mujoco: {name}.active must be boolean")
                if k in f.OPTIONAL_FIELDS:
                    continue  # body poses are derived, never an independent state variable
                arr = np.array(arr, dtype=leaf.dtype, copy=True)
                if not np.isfinite(arr).all():
                    raise ValueError(f"mujoco: nonfinite {name}.{k}")
                ranges = [slice(3, 7)] if k == f.ROOT_POSE else []
                if k == f.JOINT_POS:
                    ir = self.asset_ir(name)
                    ranges.extend(slice(q + n - 4, q+n) for q, n, _, _ in joint_slices(ir).values() if n in (4, 7))
                for coords in ranges:
                    norm = np.linalg.norm(arr[:, coords], axis=1)
                    if np.any(norm == 0):
                        raise ValueError(f"mujoco: zero quaternion for {name}.{k}")
                    arr[:, coords] /= norm[:, None]
                writes[k] = arr
        choices = {}
        for name, parts in self._slots.items():
            chosen = patches.get(name, {}).get(f.SLOT_CHOICE)
            active_patches = [(i, patches.get(p.entity, {}).get(f.ACTIVE)) for i, p in enumerate(parts)
                              if name in self.split_slots]
            if chosen is None:
                chosen = self._choices[name][ids].copy()
                for i, flag in active_patches:
                    if flag is not None:
                        chosen[flag] = i
            for i, flag in active_patches:
                if flag is not None and np.any(flag != (chosen == i)):
                    raise ValueError(f"mujoco: {name!r} must have exactly one active choice per environment")
            if self.slot_modes[name] == "reload" and np.any(chosen != self._choices[name][ids]):
                raise ValueError(f"mujoco: slot {name!r} requires a full reload to change choices")
            choices[name] = chosen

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
        if not patches or not len(ids):
            return
        if patches.keys() <= (self._ordinary.keys() | self._flexes.keys()):
            self._write_dense(ids, patches)
            commit_controller()
            return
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
                old, new = self._choices[name][row], choices[name][ri]
                alias = {k: arr[ri] for k, arr in patches.get(name, {}).items() if k != f.SLOT_CHOICE}
                split = name in self.split_slots
                if not split and old != new:
                    alias = {**{k: arr[row] for k, arr in parts[old].values.items() if k not in f.OPTIONAL_FIELDS}, **alias}
                    if parts[new].fixed:
                        alias[f.ROOT_TWIST] = np.zeros(6)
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
        self._contact_valid[ids] = False
        self._cached = None
        commit_controller()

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
                                   np.concatenate((twist[:, :3], _rotate(quat, twist[:, 3:], self.backend)), axis=1))
            if f.JOINT_POS in patch:
                sim.set_data_field(rows, "qpos", (part.q_columns,), patch[f.JOINT_POS])
            if f.JOINT_VEL in patch:
                sim.set_data_field(rows, "qvel", (part.v_columns,), patch[f.JOINT_VEL])
            for i, (aid, scale) in enumerate(part.control):
                key = _TARGET[part.ir.actuators[i].kind]
                if key in patch:
                    sim.set_data_field(rows, "ctrl", (aid,), scale * patch[key][:, i])
        sim.set_data_field(rows, "qacc_warmstart", (), 0)
        sim.forward(rows)
        self._dirty[rows] = True
        self._contact_valid[rows] = False
        self._cached = None

    def bind_deformable_attachments(self, mask=None):
        ids = self._ids(mask)
        state = self.state(mask)
        for name, flex in self._flexes.items():
            for vertex, entity, link, eq in flex.equalities:
                part = self._ordinary[entity]
                pose = state[entity][f.BODY_POSE][:, part.index.body_names.index(link)]
                delta = state[name][f.VERTEX_POS][:, vertex] - pose[:, :3]
                local = _rotate(pose[:, 3:] * (1, -1, -1, -1), delta, self.backend)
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
        pose = self._park_pose(part.slot, part.choice, 1)[0] if park else state[f.ROOT_POSE][row]
        sim = self._sim
        if part.mocap >= 0:
            sim.field(row, "mocap_pos")[part.mocap], sim.field(row, "mocap_quat")[part.mocap] = pose[:3], pose[3:]
        else:
            twist = state[f.ROOT_TWIST][row]
            sim.field(row, "qpos")[part.qroot:part.qroot+7] = pose
            sim.field(row, "qvel")[part.vroot:part.vroot+6] = 0 if park else np.r_[twist[:3], rotation(pose[3:]).T @ twist[3:]]
        if len(part.q):
            sim.field(row, "qpos")[part.q] = state[f.JOINT_POS][row]
            sim.field(row, "qvel")[part.v] = 0 if park else state[f.JOINT_VEL][row]
        for i, (aid, scale) in enumerate(part.control):
            sim.field(row, "ctrl")[aid] = 0 if park else scale * state[_TARGET[part.ir.actuators[i].kind]][row, i]

    def park_slot_choice(self, slot, choice, pose, mask):
        part = self._slots[slot][choice]
        # The slot write already parks inactive rows; core passes the same pose.
        for row in self._ids(mask):
            self._write_part(part, row, {}, park=True)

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
        self._sim.set_const(rows[constants])
        for row in rows:
            self._parked[row] = tuple(p for p in parts if p.parked[row])

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        ids = self._ids(mask)
        ir = self.asset_ir(entity)
        targets = [i for i, act in enumerate(ir.actuators) if act.kind == kind] if actuator_ids is None else list(actuator_ids)
        if any(not isinstance(i, (int, np.integer)) or not 0 <= i < len(ir.actuators) or ir.actuators[i].kind != kind
               for i in targets) or len(set(targets)) != len(targets):
            raise ValueError(f"mujoco: invalid {kind} actuator IDs for {entity!r}")
        values = _numpy(values).astype(np.float32, copy=False)
        if values.shape != (len(ids), len(targets)) or not np.isfinite(values).all():
            raise ValueError("mujoco: target shape must match selected environments and actuators, with finite values")
        if targets and len(ids):
            parts = self._entity_parts(entity)
            for part in parts:
                selected = self._choices[entity][ids] == part.choice if len(parts) > 1 else np.ones(len(ids), bool)
                rows, packed = ids[selected], values[selected]
                part.values[_TARGET[kind]][np.ix_(rows, targets)] = packed
                if part.present:
                    active = ~part.parked[rows]
                    native, scales = zip(*(part.control[j] for j in targets))
                    self._sim.set_controls(rows[active], list(native), packed[active] * np.asarray(scales))
            self._cached = None

    def reset_envs(self, mask=None):
        ids = self._ids(mask)
        self._sim.reset(ids)
        self._contact_valid[ids] = False
        self._cached = None

    def _sensor_motion(self, entity, link):
        from unienv_sim_mujoco.sensors import motion

        return motion(self, entity, link)

    def _sensor_joint_effort(self, entity, names):
        from unienv_sim_mujoco.sensors import joint_effort

        return joint_effort(self, entity, names)

    def _sensor_wrench(self, entity, link):
        from unienv_sim_mujoco.sensors import wrench

        return wrench(self, entity, link)

    def _sensor_tactile(self, entity, link, pose, size, shape, depth):
        from ._tactile import tactile

        return tactile(self, entity, link, pose, size, shape, depth)

    def step(self):
        if any(self._parked):
            # Parked parts are independent collision-free subtrees. Put them
            # back into their frozen state after each solver substep.
            for _ in range(self._substeps):
                self._sim.step(1, contacts=self._body_contacts)
                for row, parts in enumerate(self._parked):
                    for p in parts:
                        self._write_part(p, row, {}, park=True)
        else:
            self._sim.step(self._substeps, contacts=self._body_contacts)
        if self._body_contacts:
            self._contact_valid.fill(True)
            self._contact_dirty.fill(True)
        self._dirty.fill(True)
        self._cached = None
        return self.world_timestep

    def _sampled_properties(self, sample):
        result = []
        for key, part in self._parts.items():
            if not part.present:
                continue
            values = (sample.values.get(part.slot, {}).get("choices", {}).get(self._slots_by_name[part.slot].choices[part.choice].name, {})
                      if part.slot else sample.values.get(key, {}))
            check_built_scale(part, values, "mujoco")
            for prop in ("mass", "friction", "restitution"):
                if prop in values and values[prop][0] is not None:
                    result.append((part, prop, values[prop], sample.env_ids))
        return result

    def _apply_properties(self, properties):
        from .components import object_property
        for part, prop, values, rows in properties:
            object_property(self, part, prop, values, rows)

    def reload_envs(self, sample, mask):
        # The masked sampler retains reload-mode slot choices and compiled scales.
        # Reset selected solver state, then apply newly sampled row-local values.
        self.reset_envs(mask)
        self.apply_reset_sample(sample, mask)

    def apply_reset_sample(self, sample, mask=None):
        from ._overrides import apply_native_overrides

        self._apply_properties(self._sampled_properties(sample))
        apply_native_overrides(self, sample)
        self.update_scene(sample, mask)

    def close(self):
        self._close_gl()
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        if not self._render_only:
            super().close()
