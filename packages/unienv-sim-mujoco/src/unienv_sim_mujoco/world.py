"""Batched CPU MuJoCo world, sharing an MjModel and owning one MjData per row."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import numpy as np

from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.scene.sample import _mask_ids
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose
from unienv_sim.state.layout import joint_slices, slot_asset_key, slot_entity, split_slot_assets
from unienv_sim.state.spaces import entity_state_space
from unienv_sim.world import EntityIndex, Renderer, SimWorld

from .debug import DebugViz
from .model import Part, attach_physics, mj
from .render import ClassicGL, attach_visual, rotation
from .spec import BACKEND

_TARGET = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


class MujocoWorld(ClassicGL, SimWorld, Renderer):
    capabilities = BACKEND.physics.capabilities
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        self._render_only = scene is None
        if self._render_only:
            Renderer.__init__(self, num_envs=num_envs, device=device)
            return
        super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        unknown = self.options.keys() - {"timestep", "substeps", "iterations", "integrator", "threads", "cone", "impratio"}
        if unknown:
            raise ValueError(f"mujoco: unknown physics options {sorted(unknown)}")
        step = self.options.get("timestep", scene.control_dt / max(1, round(scene.control_dt / .002)))
        n = self.options.get("substeps", 1)
        if not np.isfinite(step) or step <= 0 or not isinstance(n, int) or n <= 0:
            raise ValueError("mujoco: positive finite timestep and positive integer substeps required")
        self.world_subtimestep, self.world_timestep = float(step), float(step) * n
        self._substeps = n
        self._threads = self.options.get("threads", 1)
        if not isinstance(self._threads, int) or self._threads < 1:
            raise ValueError("mujoco: threads must be a positive integer")
        self._pool = None
        self._choices = {}
        self.viz = DebugViz(self)

    def _ids(self, mask):
        return _mask_ids(mask, self.batch_size)

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._close_gl()
        if not self._render_only:
            self.viz.clear()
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
        # Validate shared settings now, then apply them to compiled inertia arrays.
        self._build_properties = self._shared_properties(self.sampled_scene())

    def compile(self):
        self._model = m = self._spec.compile()
        self._data = tuple(mj.MjData(m) for _ in range(self.batch_size))
        if not self._render_only:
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
        if "render" in self.roles:
            self._bind_render()
        for data in self._data:
            mj.mj_forward(m, data)
        if not self._render_only:
            for row in range(self.batch_size):
                self._capture(row)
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
        return self._spec if self._model is None else (self._model, self._data)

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

    def _capture(self, row):
        d = self._data[row]
        for part in self._parts.values():
            if not part.present or part.parked[row]:
                continue
            state = part.values
            pose = np.r_[d.xpos[part.root], d.xquat[part.root]]
            state[f.ROOT_POSE][row] = pose
            if part.vroot >= 0:
                v = d.qvel[part.vroot:part.vroot + 6]
                state[f.ROOT_TWIST][row] = np.r_[v[:3], rotation(pose[3:]) @ v[3:]]
            if part.q.size:
                state[f.JOINT_POS][row], state[f.JOINT_VEL][row] = d.qpos[part.q], d.qvel[part.v]
            bids = np.asarray(part.index.native_body_ids)
            if np.any(bids < 0):
                state[f.BODY_POSE][row] = body_poses_from_joints(
                    part.ir, pose[None, :], d.qpos[part.q][None, :])[0]
            native = bids >= 0
            state[f.BODY_POSE][row, native] = np.c_[d.xpos[bids[native]], d.xquat[bids[native]]]

    def state(self, mask=None):
        if mask is None and self._cached is not None:
            return self._with_controller_state(self._cached)
        ids = self._ids(mask)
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
            d = self._data[row]
            d.qacc_warmstart[:] = 0
            with self._collision_masks(row):
                mj.mj_forward(self._model, d)
            self._capture(row)
            # Publish FK of inactive variants in their logical, not parked, coordinates.
            for part in changed:
                if part.parked[row]:
                    q = part.values.get(f.JOINT_POS)
                    part.values[f.BODY_POSE][row] = body_poses_from_joints(
                        part.ir, part.values[f.ROOT_POSE][row:row+1], None if q is None else q[row:row+1])[0]
            self._contacts[row] = np.nan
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
        d = self._data[row]
        if part.mocap >= 0:
            d.mocap_pos[part.mocap], d.mocap_quat[part.mocap] = pose[:3], pose[3:]
        else:
            twist = state[f.ROOT_TWIST][row]
            d.qpos[part.qroot:part.qroot+7] = pose
            d.qvel[part.vroot:part.vroot+6] = 0 if park else np.r_[twist[:3], rotation(pose[3:]).T @ twist[3:]]
        if len(part.q):
            d.qpos[part.q] = state[f.JOINT_POS][row]
            d.qvel[part.v] = 0 if park else state[f.JOINT_VEL][row]
        for i, (aid, scale) in enumerate(part.control):
            d.ctrl[aid] = 0 if park else scale * state[_TARGET[part.ir.actuators[i].kind]][row, i]

    def park_slot_choice(self, slot, choice, pose, mask):
        part = self._slots[slot][choice]
        # The slot write already parks inactive rows; core passes the same pose.
        for row in self._ids(mask):
            self._write_part(part, row, {}, park=True)

    @contextmanager
    def _collision_masks(self, row):
        # Serial scoped changes to the shared model, not an independent toggle API.
        # Explicit pairs bypass geom filters, and are rejected at build for slots.
        parked = [p.gids for parts in self._slots.values() for p in parts if p.present and p.parked[row]]
        if not parked:
            yield
            return
        ids = np.concatenate(parked)
        m = self._model
        t, a = m.geom_contype[ids], m.geom_conaffinity[ids]
        m.geom_contype[ids] = m.geom_conaffinity[ids] = 0
        # Broadphase body masks are compiled unions; retaining the originals is
        # conservative and harmless (the narrowphase checks the geom masks).
        try:
            yield
        finally:
            m.geom_contype[ids], m.geom_conaffinity[ids] = t, a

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
        if targets:
            for ri, row in enumerate(ids):
                part = self._part_at(entity, row)
                part.values[_TARGET[kind]][row, targets] = values[ri]
                if part.present and not part.parked[row]:
                    for i, target in zip(targets, values[ri]):
                        aid, scale = part.control[i]
                        self._data[row].ctrl[aid] = target * scale
            self._cached = None

    def reset_envs(self, mask=None):
        for row in self._ids(mask):
            mj.mj_resetData(self._model, self._data[row])
            self._contacts[row] = np.nan
        self._cached = None

    def step(self):
        # User opts in to worker threads for heavier scenes. Park-mode collision
        # mask overrides are deliberately serial because the MjModel is shared.
        if self._threads > 1 and self.batch_size > 1 and "park" not in self.slot_modes.values():
            if self._pool is None:
                self._pool = ThreadPoolExecutor(max_workers=min(self._threads, self.batch_size))
            list(self._pool.map(self._step_row, range(self.batch_size)))
        else:
            for row in range(self.batch_size):
                self._step_row(row)
        self._cached = None
        return self.world_timestep

    def _step_row(self, row):
        m, d = self._model, self._data[row]
        inactive = [p for parts in self._slots.values() for p in parts if p.present and p.parked[row]]
        with self._collision_masks(row):
            for _ in range(self._substeps):
                mj.mj_step(m, d)
                for p in inactive:
                    self._write_part(p, row, {}, park=True)
        forces = self._contacts[row]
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
        # mj_step integrates qpos but leaves position-dependent arrays at
        # the last force evaluation. Refresh just kinematics, not forces.
        mj.mj_kinematics(m, d)
        mj.mj_comPos(m, d)
        mj.mj_camlight(m, d)
        self._capture(row)

    def _shared_properties(self, sample):
        result = []
        for key, part in self._parts.items():
            if not part.present:
                continue
            values = (sample.values.get(part.slot, {}).get("choices", {}).get(self._slots_by_name[part.slot].choices[part.choice].name, {}) if part.slot
                      else sample.values.get(key, {}))
            self._validate_scale(key, values)
            for prop in ("mass", "friction", "restitution"):
                if prop in values and values[prop][0] is not None:
                    x = values[prop]
                    if np.any(x != x[0]):
                        raise ValueError(f"mujoco: {key}.{prop} must be shared by all environments")
                    result.append((part, prop, float(x[0])))
        return result

    def _apply_properties(self, properties):
        from .components import object_property
        for part, prop, value in properties:
            object_property(self, part, prop, value)

    def apply_reset_sample(self, sample, mask=None):
        self._apply_properties(self._shared_properties(self.sampled_scene()))
        self.update_scene(sample, mask)

    def close(self):
        self._close_gl()
        if not self._render_only:
            if getattr(self, "_pool", None) is not None:
                self._pool.shutdown()
                self._pool = None
            super().close()
