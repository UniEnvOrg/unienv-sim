"""Stateful UniEnv adapter, scene sampling and MjSpec composition for MJX."""
from functools import partial
from types import MappingProxyType

from ._jax import jax, jnp
import mujoco as mj
from mujoco import mjx
import numpy as np

from unienv_interface.backends.jax import JaxComputeBackend
from unienv_interface.space import DictSpace
from unienv_interface.world import FuncWorldBasedWorld
from unienv_sim.state import fields as f
from unienv_sim.state import entity_state_space
from unienv_sim.world.sim_world import SimWorld
from unienv_sim_mujoco import _native_options
from unienv_sim_mujoco import family
from unienv_sim_mujoco._checkpoint import Checkpoint
from unienv_sim_mujoco._overrides import bind_native_overrides, native_writes, prepare_native_drives
from unienv_sim_mujoco._scene import attach_entities
from unienv_sim_mujoco.components import _geoms

from .cache import configure_compilation_cache
from .functional import MjxFuncWorld, select_rows
from .spec import BACKEND


_MASS_FIELDS = {"body_mass", "body_inertia", "body_invweight0", "body_subtreemass", "dof_invweight0",
                "tendon_invweight0"}
_CHANGED_INERTIA = {"body_mass", "mass_only", "body_inertia", "body_ipos", "body_iquat", "dof_armature"}


def _bucket_ids(ids, size):
    n = len(ids)
    if not n:
        return ids
    capacity = min(size, 1 << (n - 1).bit_length())
    # The extra gather lanes are discarded. Extra scatter lanes are dropped.
    return np.pad(ids, (0, capacity - n), constant_values=size)


@jax.jit
def _gather_rows(tree, ids):
    return jax.tree.map(lambda value: value[ids], tree)


@partial(jax.jit, static_argnums=1)
def _trim_rows(tree, n):
    return jax.tree.map(lambda value: value[:n], tree)


@partial(jax.jit, static_argnums=1)
def _pad_rows(tree, capacity):
    return jax.tree.map(lambda value: jnp.pad(value, ((0, capacity - len(value)),) + ((0, 0),) * (value.ndim - 1)), tree)


@jax.jit
def _scatter_rows(tree, updates, ids):
    # Padded indices are all out of bounds and are never applied.
    return jax.tree.map(lambda old, new: old.at[ids].set(new, mode="drop", indices_are_sorted=True), tree, updates)


def _device(device):
    if device is None:
        return jax.devices()[0]
    if isinstance(device, jax.Device):
        return device
    platform, sep, idx = str(device).partition(":")
    platform = "gpu" if platform == "cuda" else platform
    try:
        devices = jax.devices(platform)
        if sep:
            return next(d for d in devices if d.id == int(idx))
        return devices[0]
    except (RuntimeError, ValueError, IndexError, StopIteration) as exc:
        raise ValueError(f"mjx: JAX device {device!r} is unavailable") from exc


def _ratio(value):
    log = -jnp.log(jnp.maximum(value, jnp.finfo(value.dtype).tiny))
    return jnp.where(value == 0, 1., log / jnp.hypot(jnp.pi, log))


def _put_properties(state, writes, mask):
    """Apply a static sequence of model column edits in one dispatch."""
    params = dict(state.parameters)
    for name, index, value in writes:
        if name == "body_mass":
            a = params["body_mass"][(slice(None), *index)]
            ni = (slice(None), *index, slice(None))
            inertia = params["body_inertia"]
            scale = jnp.where(a > 0, value / jnp.where(a > 0, a, 1), 1.)
            params["body_inertia"] = inertia.at[ni].set(inertia[ni] * scale[..., None])
        name = "body_mass" if name == "mass_only" else name
        dest = (slice(None), *index)
        a = params[name]
        params[name] = a.at[dest].set(value if mask is None else select_rows(a[dest], value, mask))
    # Preserve every unselected inertia row when the mass path also scaled it.
    if mask is not None:
        params["body_inertia"] = select_rows(state.parameters["body_inertia"], params["body_inertia"], mask)
    d = state.data
    return state._replace(parameters=params, contact_valid=(jnp.zeros_like(state.contact_valid) if mask is None
                                                             else state.contact_valid & ~mask),
                          data=d.replace(qacc_warmstart=(jnp.zeros_like(d.qacc_warmstart) if mask is None else
                                         jnp.where(mask[:, None], 0., d.qacc_warmstart))))


class MjxWorld(family.FamilyWorldMixin, SimWorld, FuncWorldBasedWorld):
    """SimWorld-facing facade over UniEnv's state holder and the pure MJX world."""

    capabilities = BACKEND.physics.capabilities
    # SimWorld owns these descriptors before a functional model is compiled.
    backend = JaxComputeBackend
    device = batch_size = world_timestep = world_subtimestep = None

    def __init__(self, scene, *, num_envs, device=None, seed=None, options=None):
        SimWorld.__init__(self, scene, num_envs=num_envs, device=device, seed=seed, options=options)
        FuncWorldBasedWorld.__init__(self, None)
        self.backend = JaxComputeBackend
        self.device = _device(device)
        dt, self._substeps, self._physics_options = family.physics_options(scene, self.options, BACKEND)
        self.world_subtimestep, self.world_timestep = dt, dt * self._substeps
        if "compilation_cache_dir" in self.options:
            configure_compilation_cache(self.options["compilation_cache_dir"])
        self._host = None
        self._cached = self._space = self._index = None
        self._contact_cache = None

    # WorldEnv checks periods before the scene is compiled. SimWorld already
    # knows the period; the generic adapter would delegate to a not-yet-built model.
    is_control_timestep_compatible = SimWorld.is_control_timestep_compatible

    @property
    def state_space(self):
        if self._space is None:
            raise RuntimeError("mjx: build the scene before reading state_space")
        return self._with_controller_space(self._space)

    @property
    def index(self):
        return self._index

    @property
    def native(self):
        return self._spec if self._host is None else (self.func_world.model, self.world_state)

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._host = self._cached = self._space = self._index = self.world_state = None
        self._contact_cache = None
        self._sensor_motion_readers = {}
        self._spec = family.new_spec()
        family.apply_physics_options(self._spec.option, scene, self.world_subtimestep, self._physics_options,
                                     self.options.get("option", {}), BACKEND.name)
        self._parts, self._ordinary, self._slots, _, _, _ = attach_entities(
            self._spec, scene, sample, physics_assets, visual_assets, roles,
            render_only=False, split_slots=self.split_slots, slot_modes=self.slot_modes, backend="mjx")
        self._record_built_assets()

    def _build_spaces(self):
        def make_space(part):
            return entity_state_space(None if part is None else part.ir, self.batch_size, backend=self.backend,
                                      device=self.device, dtype=self._dtype, body_pose=part is not None)

        index = {p.key: p.index for p in self._parts.values()}
        spaces, index, active = family.build_state_spaces(self, make_space, int_dtype=jnp.int32,
                                                          device=self.device, index=index)
        entities, aliases, choices = dict(self._ordinary), {}, {}
        for name, part in active.items():
            choices[name] = part.choice
            if name in self.split_slots:
                aliases[name] = part.entity
                entities.update((p.entity, p) for p in self._slots[name])
            else:
                entities[name] = part
        self._index = MappingProxyType(index)
        self._space = DictSpace(self.backend, spaces, device=self.device)
        return entities, aliases, choices

    def compile(self):
        prepare_native_drives(self)
        host = self._spec.compile()
        for p in self._parts.values():
            p.bind(host)
        fields = bind_native_overrides(self, host) | _MASS_FIELDS | {"geom_friction", "geom_solref"}
        try:
            model = mjx.put_model(host, device=self.device, impl="jax")
        except (NotImplementedError, ValueError) as exc:
            raise ValueError(f"mjx: cannot lower composed scene to the JAX implementation: {exc}") from exc
        self._dtype = model.qpos0.dtype
        params = {k: jax.device_put(jnp.broadcast_to(getattr(model, k), (self.batch_size, *getattr(model, k).shape)), self.device)
                  for k in sorted(fields)}
        self._host = host
        _native_options.observe(self, mj, host.opt, "mjx", model.opt)
        entities, aliases, choices = self._build_spaces()
        with jax.default_device(self.device):
            self.func_world = MjxFuncWorld(host, model, self._space, entities, aliases, choices,
                                           params, self.device, self._substeps)
        self.func_world.index = self.index
        self.func_world.control_dt = self.scene.control_dt
        self._checkpoint = Checkpoint("mjx")
        self.world_state = self.func_world.initial()
        self._apply_sample(self.sampled_scene(), None)

    def reload(self, *, seed=None, mask=None, **kwargs):
        full = mask is None or not self._compiled
        SimWorld.reload(self, seed=seed, mask=mask, **kwargs)
        # Masked reload flows through the UniEnv adapter from reload_envs. Full
        # reload invalidates node state now; the new functional topology exists
        # only after stage 2 and is installed in compile().
        if full or not len(self._ids(mask)):
            self.reload_generation += 1
            self.reload_mask = None if full else mask

    def after_reload(self, *, seed=None, mask=None, **kwargs):
        full = not self._compiled
        SimWorld.after_reload(self, seed=seed, mask=mask, **kwargs)
        if full:
            self.func_world._initial = self.world_state

    def reset_envs(self, mask=None):
        FuncWorldBasedWorld.reset(self, mask=self._mask(mask))
        self._cached = None

    def reload_envs(self, sample, mask):
        # Keep build-time overrides and runtime property edits not resampled by the
        # core; reset native solver memory using the functional reload operation.
        template = self.func_world.initial()._replace(parameters=self.world_state.parameters)
        FuncWorldBasedWorld.reload(self, mask=self._mask(mask), template=template)
        self._apply_sample(sample, mask)
        self._cached = None

    def apply_reset_sample(self, sample, mask=None):
        self._apply_sample(sample, mask)

    def after_reset(self, *, seed=None, mask=None, **kwargs):
        SimWorld.after_reset(self, seed=seed, mask=mask, **kwargs)

    def sensor_field(self, key: str) -> jax.Array:
        data = self.world_state.data
        return getattr(data, key) if hasattr(data, key) else getattr(data._impl, key)

    def _sensor_motion(self, entity, link):
        from .sensors import motion

        key = entity, link
        if key not in self._sensor_motion_readers:
            self._sensor_motion_readers[key] = motion(self, *key)
        return self._sensor_motion_readers[key](self.world_state.data)

    def _sensor_wrench(self, entity, link):
        from .sensors import wrench

        return wrench(self, entity, link)

    def _sensor_tactile(self, entity, link, pose, size, shape, depth):
        from .sensors import tactile

        return tactile(self, entity, link, pose, size, shape, depth)

    def step(self):
        self._cached = self._contact_cache = None
        return FuncWorldBasedWorld.step(self)

    def step_with_targets(self, commands, *, mask=None, fields=()):
        """Low-overhead physics tick with packed targets and full-batch observations.

        Commands are ``(entity, kind, values, actuator_ids)``. All validation
        finishes before publishing a new world state. This is a physics method:
        it does not run environment nodes or recorder hooks.
        """
        rows = self._ids(mask)
        fields = tuple(tuple(field) for field in fields)
        for entity, key in fields:
            self.func_world.state_space[entity][key]
        controls, targets = [], []
        for entity, kind, values, actuator_ids in commands:
            if kind not in family.TARGET_FIELD_BY_KIND:
                raise ValueError(f"mjx: unknown actuator kind {kind!r}")
            _, ids = self.func_world.actuator_indices(entity, kind, actuator_ids)
            values = self._packed(values, rows, (len(ids),), self._dtype)
            if not bool(jnp.isfinite(values).all()):
                raise ValueError("mjx: actuator targets must be finite")
            controls.append((entity, kind, tuple(ids)))
            targets.append(values)
        write_mask = None if len(rows) == self.batch_size else self._mask(mask)
        state, dt, observation = self.func_world.step_with_targets(
            self._require_state(), tuple(controls), tuple(targets), mask=write_mask, fields=fields)
        self.world_state = state
        self._cached = self._contact_cache = None
        return dt, observation

    def _mask(self, mask):
        return None if mask is None else self.backend.asarray(mask, dtype=jnp.bool_, device=self.device)

    def state(self, mask=None, *, include_native=False):
        if include_native:
            ids = self._ids(mask)
            leaves, _ = self._checkpoint_leaves()
            if len(ids) != self.batch_size:
                leaves = self._gather_packed(leaves, ids)
            return self._checkpoint.pack(self.state(mask), {"leaves": leaves}, len(ids))
        state = self._require_state()
        if self._cached is None or self._cached[0] is not state:
            self._cached = state, self.func_world.state(state)
        result = self._cached[1]
        if mask is not None:
            ids = self._ids(mask)
            if len(ids) != self.batch_size:
                result = self._gather_packed(result, ids)
        return self._with_controller_state(result, mask)

    def _gather_packed(self, tree, ids):
        if not len(ids):
            return _trim_rows(tree, 0)
        padded = _bucket_ids(ids, self.batch_size)
        gathered = _gather_rows(tree, jax.device_put(padded, self.device))
        return gathered if len(padded) == len(ids) else _trim_rows(gathered, len(ids))

    def _packed(self, values, row_ids, shape, dtype):
        value = self.backend.asarray(values, dtype=dtype, device=self.device)
        if value.shape != (len(row_ids), *shape):
            raise ValueError(f"mjx: expected packed shape {(len(row_ids), *shape)}, got {value.shape}")
        if len(row_ids) != self.batch_size:
            value = jnp.zeros_like(value, shape=(self.batch_size, *shape)).at[row_ids].set(value)
        return value

    def _part(self, name):
        fw = self.func_world
        return fw.entities[fw.aliases.get(name, name)]

    def _checkpoint_leaves(self):
        # Static metadata stays in the compiled tree. Store only row-batched arrays,
        # including all solver memory and model parameters in the functional state.
        leaves, layout = jax.tree.flatten(self._require_state())
        return {str(i): value for i, value in enumerate(leaves)}, layout

    def _restore_checkpoint(self, fields, mask):
        ids = self._ids(mask)
        leaves, layout = self._checkpoint_leaves()
        native = self._checkpoint.validate(fields, len(ids), {"leaves": leaves},
            lambda value: jax.device_put(value, self.device))
        _, commit = self._stage_controller_write({k: v for k, v in fields.items() if k != f.NATIVE}, mask)
        if not len(ids):
            return
        updates = native["leaves"]
        if len(ids) != self.batch_size:
            padded = _bucket_ids(ids, self.batch_size)
            if len(padded) != len(ids):
                updates = _pad_rows(updates, len(padded))
            updates = _scatter_rows(leaves, updates, jax.device_put(padded, self.device))
        self.world_state = jax.tree.unflatten(layout, [updates[k] for k in leaves])
        self._cached = self._contact_cache = None
        commit()

    def write_state(self, fields, mask=None):
        if f.NATIVE in fields:
            self._restore_checkpoint(fields, mask)
            return
        ids = self._ids(mask)
        if not len(ids):
            return
        fields, commit = self._stage_controller_write(fields, mask)
        updates = {}
        for name, values in fields.items():
            part = self._part(name)
            patch = {}
            for k, v in values.items():
                leaf = self._space[name][k]
                if k in f.OPTIONAL_FIELDS:
                    continue
                if k in (f.SLOT_CHOICE, f.ACTIVE):
                    expected = self.func_world.slot_choice[name] if k == f.SLOT_CHOICE else part.present
                    arr = np.asarray(v)
                    ok = arr.dtype.kind in ("iu" if k == f.SLOT_CHOICE else "b")
                    if not ok or arr.shape != (len(ids),) or not np.all(arr == expected):
                        raise ValueError(f"mjx: {name}.{k} cannot change in reload-mode slots until a full reload")
                    continue
                value = self._packed(v, ids, leaf.shape[1:], leaf.dtype)
                if not bool(jnp.isfinite(value).all()):
                    raise ValueError(f"mjx: nonfinite state {name}.{k}")
                if k == f.ROOT_TWIST and part.fixed and bool(jnp.any(value != 0)):
                    raise ValueError(f"mjx: {name!r} is fixed; its root twist must be zero")
                ranges = [slice(3, 7)] if k == f.ROOT_POSE else []
                if k == f.JOINT_POS:
                    ranges += family.quaternion_slices(part.ir)
                if any(not bool(jnp.all(jnp.any(value[ids, r] != 0, axis=-1))) for r in ranges):
                    raise ValueError(f"mjx: invalid zero quaternion in {name}.{k}")
                patch[k] = value
            if patch:
                updates[name] = patch
        if updates:
            self.world_state = self.func_world.write_state(self._require_state(), updates, self._mask(mask))
            self._cached = None
        commit()

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        if kind not in family.TARGET_FIELD_BY_KIND:
            raise ValueError(f"mjx: unknown actuator kind {kind!r}")
        rows = self._ids(mask)
        _, ids = self.func_world.actuator_indices(entity, kind, actuator_ids)
        value = self._packed(values, rows, (len(ids),), self._dtype)
        if not bool(jnp.isfinite(value).all()):
            raise ValueError("mjx: actuator targets must be finite")
        if len(rows) and len(ids):
            self.world_state = self.func_world.set_actuator_targets(self._require_state(), entity, kind, value,
                                                                  tuple(ids), self._mask(mask))
            self._cached = None

    def _apply_sample(self, sample, mask):
        from .components import property_columns

        ids = sample.env_ids
        writes = []
        host = self._host
        for p, prop, sampled in family.iter_sampled_properties(self, sample, BACKEND.name):
            bids = np.asarray(p.index.native_body_ids)
            value = np.asarray(sampled, dtype=float)
            if prop == "mass":
                bodies = bids[bids >= 0]
                fraction = host.body_mass[bodies]
                if fraction.sum() <= 0 or np.any(~np.isfinite(value) | (value <= 0)):
                    raise ValueError(f"mjx: {p.key!r} mass needs finite positive mass and native inertia")
                writes.extend(("body_mass", (int(bid),), value * frac)
                              for bid, frac in zip(bodies, fraction / fraction.sum()) if frac)
            else:
                target = [b for b in bids if len(_geoms(host, b))]
                if not target:
                    raise ValueError(f"mjx: {p.key!r}.{prop} requires contact geometry")
                writes.extend(property_columns(host, target, prop, np.broadcast_to(value[:, None], (len(ids), len(target)))))
        writes.extend(native_writes(self, host, sample))
        self._edit_parameters(writes, ids, mask)

    def _edit_parameters(self, writes, ids, mask):
        if not writes or not len(ids):
            return
        # Parameter edits are lifecycle operations, not part of step's graph.
        packed = [(name, idx, self._packed(v, ids, np.shape(v)[1:], self._dtype)) for name, idx, v in writes]
        selected = self._mask(mask)
        result = _put_properties(self._require_state(), packed, selected)
        if any(name in _CHANGED_INERTIA for name, _, _ in writes):
            params = self.func_world._update_constants(result.parameters)
            if selected is not None:
                params = jax.tree.map(lambda a, b: select_rows(a, b, selected), result.parameters, params)
            result = result._replace(parameters=params)
        self.world_state = result
        self._cached = None

    def close(self):
        SimWorld.close(self)
        self._cached = self.world_state = self.func_world = self._spec = self._host = None
        self._contact_cache = None
        self._compiled = False
