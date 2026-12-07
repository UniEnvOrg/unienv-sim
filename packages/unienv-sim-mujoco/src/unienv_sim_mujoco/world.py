"""Batched CPU MuJoCo world, sharing an MjModel and owning one MjData per row."""

from copy import copy

import numpy as np

from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.scene.sample import _mask_ids
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import _rotate, body_poses_from_joints, compose_pose
from unienv_sim.state.layout import joint_slices, slot_asset_key, slot_entity, split_slot_assets
from unienv_sim.state.spaces import entity_state_space
from unienv_sim.world import EntityIndex, Renderer, SimWorld

from .batched import SimulationBatch, worker_count
from .model import Part, attach_physics, mj
from .render import ClassicGL, attach_visual, rotation
from .spec import BACKEND

_TARGET = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


class MujocoWorld(ClassicGL, SimWorld, Renderer):
    capabilities = BACKEND.physics.capabilities
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        self._render_only = scene is None
        self._sim = None
        if self._render_only:
            Renderer.__init__(self, num_envs=num_envs, device=device)
            return
        super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        unknown = self.options.keys() - {"timestep", "substeps", "iterations", "integrator", "threads", "cone", "impratio", "render_gpu"}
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
        return _mask_ids(mask, self.batch_size)

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._close_gl()
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        self._model = None
        self.roles = roles
        self.scene = scene
        self._spec = mj.MjSpec()
        self._spec.compiler.alignfree = False
        self._spec.compiler.fusestatic = False
        self._spec.copy_during_attach = True
        self._parts, self._ordinary, self._slots, self._split_owner = {}, {}, {}, {}
        self._visuals = []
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
        def add(key, entity, fixed, values, pose, slot="", choice=0, present=True):
            prefix = f"__entity{len(self._parts)}:"
            handle = physics_assets[key]
            part = Part(key, entity, handle.ir, prefix, prefix + "root", slot, choice, fixed, present=present)
            self._parts[key] = part
            if not present:
                return part
            if not self._render_only:
                self._validate_scale(key, values)
                path = handle.file("mjcf")
                attach_physics(self._spec, path, part, pose, handle)
            if "render" in roles:
                visual = visual_assets[key].file("mjcf")
                if self._render_only or visual != path:
                    self._visuals.append(attach_visual(self._spec, visual, part, visual_assets[key]))
                    part.has_separate_visuals = True
            return part

        for entity in (*scene.robots, *scene.objects):
            values = sample.values[entity.name]
            self._ordinary[entity.name] = add(entity.name, entity.name,
                entity.fixed_base if hasattr(entity, "fixed_base") else entity.fixed, values,
                values["base_pose" if "base_pose" in values else "pose"][0])
        for slot in scene.slots:
            if not self._render_only and self.slot_modes[slot.name] == "native":
                raise ValueError(f"mujoco: native slots are unsupported ({slot.name!r})")
            self._slots[slot.name] = []
            values = sample.values[slot.name]
            for i, obj in enumerate(slot.choices):
                entity = slot_entity(slot.name, obj.name) if slot.name in self.split_slots else slot.name
                if entity != slot.name:
                    self._split_owner[entity] = slot.name, i
                local = values["choices"][obj.name]
                self._slots[slot.name].append(add(slot_asset_key(slot.name, obj.name), entity, obj.fixed,
                    local, compose_pose(values["pose"][0], local["pose"][0]), slot.name, i,
                    present=self._render_only or slot.mode != "reload" or i == values["choice"][0]))
        if self._render_only:
            self.compile()

    @staticmethod
    def _validate_scale(key, values):
        if "scale" in values and not np.all(np.asarray(values["scale"].tolist()) == 1):
            raise ValueError(f"mujoco: non-unit scale is unsupported for {key!r}")

    def prepare(self, mask=None):
        # The model remains uncompiled for native reload-stage2 nodes to edit.
        # Retain the sampled properties to apply to compiled inertia arrays.
        self._build_properties = self._sampled_properties(self.sampled_scene())

    def compile(self):
        self._model = m = self._spec.compile()
        if self._render_only:
            self._render_scratch = mj.MjData(m)
            mj.mj_forward(m, self._render_scratch)
        else:
            self._sim = SimulationBatch(m, self.batch_size, self._threads)
            self._private_models = {}
            self._park_models = {}
            self._parked = [()] * self.batch_size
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
            self._build_state_spaces()
            self._apply_properties(getattr(self, "_build_properties", ()))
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
        """The model for the given row, including any property overrides/collision masks."""
        if not 0 <= row < self.batch_size:
            raise IndexError(row)
        return self._sim.models[row]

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
        qpos, qvel = sim.pack(ids, "qpos"), sim.pack(ids, "qvel")
        if sim.poses_current:
            xpos, xquat = sim.pack(ids, "xpos"), sim.pack(ids, "xquat")
        else:
            # Leave the last native constraint solution alone for Contact.
            # Joint/scene coordinates suffice for portable link poses.
            mcpos, mcquat = sim.pack(ids, "mocap_pos"), sim.pack(ids, "mocap_quat")
        for part in self._parts.values():
            if not part.present:
                continue
            active = ~part.parked[ids]
            dest = ids[active]
            if not len(dest):
                continue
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
                state[f.ROOT_TWIST][dest] = np.concatenate((v[:, :3], _rotate(pose[:, 3:], v[:, 3:], self.backend)), axis=-1)
            q = qpos[np.ix_(active, part.q)]
            if part.q.size:
                state[f.JOINT_POS][dest], state[f.JOINT_VEL][dest] = q, qvel[np.ix_(active, part.v)]
            bids = np.asarray(part.index.native_body_ids)
            if not sim.poses_current or np.any(bids < 0):
                state[f.BODY_POSE][dest] = body_poses_from_joints(part.ir, pose, q)
            if sim.poses_current:
                native = bids >= 0
                state[f.BODY_POSE][np.ix_(dest, native)] = np.concatenate((xpos[np.ix_(active, bids[native])],
                    xquat[np.ix_(active, bids[native])]), axis=-1)
        self._dirty[ids] = False

    def _enable_contacts(self):
        self._body_contacts = True

    def _contact_forces(self, row):
        forces = self._contacts[row]
        if not self._contact_valid[row]:
            return None
        if self._contact_dirty[row]:
            d = self._sim.snapshot(row)
            m = self.native_model(row)
            forces.fill(0)
            force6 = np.zeros(6)
            for ci in range(d.ncon):
                contact = d.contact[ci]
                g1, g2 = contact.geom
                if g1 < 0 or g2 < 0 or contact.efc_address < 0:
                    continue
                mj.mj_contactForce(m, d, ci, force6)
                force = contact.frame.reshape(3, 3).T @ force6[:3]
                forces[m.geom_bodyid[g1]] -= force
                forces[m.geom_bodyid[g2]] += force
            self._contact_dirty[row] = False
        return forces

    def state(self, mask=None):
        if mask is None and self._cached is not None:
            return self._with_controller_state(self._cached)
        ids = self._ids(mask)
        self._refresh(ids)
        state = {name: {k: arr[ids] for k, arr in part.values.items()} for name, part in self._ordinary.items()}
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
        for ent in state.values():
            for arr in ent.values():
                arr.flags.writeable = False
        if mask is None:
            self._cached = state
        return self._with_controller_state(state, mask)

    def write_state(self, fields, mask=None):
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
                arr = np.asarray(value)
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
            self._sim.field(row, "qacc_warmstart")[:] = 0
            self._update_park_model(row)
            # Publish FK of inactive variants in their logical, not parked, coordinates.
            for part in changed:
                if part.parked[row]:
                    q = part.values.get(f.JOINT_POS)
                    part.values[f.BODY_POSE][row] = body_poses_from_joints(
                        part.ir, part.values[f.ROOT_POSE][row:row+1], None if q is None else q[row:row+1])[0]
        if self._park_models:
            live = {id(m) for m in self._sim.models}
            self._park_models = {pattern: m for pattern, m in self._park_models.items() if id(m) in live}
        self._sim.rebind_models()
        self._sim.forward(ids)
        self._dirty[ids] = True
        self._contact_valid[ids] = False
        self._cached = None
        commit_controller()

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

    def _update_park_model(self, row):
        parked = tuple(p for parts in self._slots.values() for p in parts if p.present and p.parked[row])
        self._parked[row] = parked
        pattern = tuple(p.key for p in parked)
        m = self._private_models.get(row)
        if m is not None:
            m.geom_contype[:] = self._model.geom_contype
            m.geom_conaffinity[:] = self._model.geom_conaffinity
        elif not pattern:
            self._sim.models[row] = self._model
            return
        elif pattern in self._park_models:
            self._sim.models[row] = self._park_models[pattern]
            return
        else:
            m = self._park_models[pattern] = copy(self._model)
        if pattern:
            gids = np.concatenate([p.gids for p in parked])
            m.geom_contype[gids] = 0
            m.geom_conaffinity[gids] = 0
        self._sim.models[row] = m

    def _private_model(self, row):
        if row not in self._private_models:
            self._private_models[row] = m = copy(self._sim.models[row])
            self._sim.models[row] = m
        return self._private_models[row]

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        ids = self._ids(mask)
        ir = self.asset_ir(entity)
        targets = [i for i, act in enumerate(ir.actuators) if act.kind == kind] if actuator_ids is None else list(actuator_ids)
        if any(not isinstance(i, (int, np.integer)) or not 0 <= i < len(ir.actuators) or ir.actuators[i].kind != kind
               for i in targets) or len(set(targets)) != len(targets):
            raise ValueError(f"mujoco: invalid {kind} actuator IDs for {entity!r}")
        values = np.asarray(values, np.float32)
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
            self._validate_scale(key, values)
            for prop in ("mass", "friction", "restitution"):
                if prop in values and values[prop][0] is not None:
                    result.append((part, prop, values[prop], sample.env_ids))
        return result

    def _apply_properties(self, properties):
        from .components import object_property
        for part, prop, values, rows in properties:
            object_property(self, part, prop, values, rows)

    def apply_reset_sample(self, sample, mask=None):
        self._apply_properties(self._sampled_properties(sample))
        self.update_scene(sample, mask)

    def close(self):
        self._close_gl()
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        if not self._render_only:
            super().close()
