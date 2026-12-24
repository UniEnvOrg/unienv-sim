"""Stateful UniEnv adapter for the pure MJX simulation."""
from __future__ import annotations

from functools import partial
from types import MappingProxyType

from ._jax import jax, jnp  # isort: skip
# isort: split
from collections.abc import Sequence

import mujoco as mj
from mujoco import mjx
import numpy as np
from unienv_interface.backends.jax import JaxComputeBackend
from unienv_interface.space import DictSpace
from unienv_interface.world import FuncWorldBasedWorld
from unienv_sim.assets.asset import Assets
from unienv_sim.components.contracts import (
    contact_entity_kinds,
    contact_partner,
    validate_contact_endpoints,
)
from unienv_sim.errors import SelectionError, UnienvSimError, unsupported
from unienv_sim.scene.sample import SceneSample
from unienv_sim.scene.spec import SceneSpec
from unienv_sim.state import entity_state_space
from unienv_sim.state import fields as f
from unienv_sim.state.fields import StateDict
from unienv_sim.state.slots import validate_slot_rows
from unienv_sim.state.spaces import deformable_state_space
from unienv_sim.world._runtime_writes import batched_body_properties, dynamic_body_properties, runtime_body_properties_option
from unienv_sim.world.sim_world import ActuatorTargetKind, Role, SimWorld
from unienv_sim_mujoco.assembly import attach_entities, iter_sampled_properties
from unienv_sim_mujoco.components import apply_fixed_properties
from unienv_sim_mujoco.bindings import (
    build_state_spaces,
)
from unienv_sim_mujoco.checkpoint import Checkpoint
from unienv_sim_mujoco.contacts import (
    body_contact_geoms,
    direct_restitution_mask,
    warn_warp_contact_conditioning,
)
from unienv_sim_mujoco.flex import attach_flexes, configure_flex
from unienv_sim_mujoco.native_elements import (
    add_partner_sensors,
    contact_body_names,
    partner_reader,
)
from unienv_sim_mujoco.options import (
    apply_physics_options,
    new_spec,
    observe,
    physics_options,
)
from unienv_sim_mujoco.overrides import (
    bind_native_overrides,
    native_writes,
    prepare_native_drives,
)
from unienv_sim_mujoco.world_hooks import FamilyWorldMixin

from ._upstream import (
    checkpoint_solver_fields,
    data_field,
    put_checked_model,
    restore_checkpoint_solver_fields,
)
from .cache import configure_compilation_cache
from .components import PROPERTY_FIELDS, BodyProperties, property_columns
from .functional import MjxFuncWorld, put_properties
from .sensors import (
    add_net_contact_sensors,
    motion,
    size_contact_sensors,
    tactile,
    wrench,
)
from .spec import BACKEND, JOINT_SPRING_RULES, MODEL_RULES, RESTITUTION_RULES, physics_speed

_CONSTANT_OUTPUTS = {"body_invweight0", "body_subtreemass", "dof_invweight0", "tendon_invweight0"}
_CHANGED_INERTIA = {"body_mass", "mass_only", "body_inertia", "body_ipos", "body_iquat", "dof_armature"}

# The MJX Data equivalents of MuJoCo's mjSTATE_INTEGRATION flags. Forward
# reconstructs caches; do not serialize intermediate solver matrices or Jacobians.
_INTEGRATION = ("time", "qpos", "qvel", "act", "history", "qacc_warmstart", "plugin_state", "plastic", "ctrl",
                "qfrc_applied", "xfrc_applied", "eq_active", "mocap_pos", "mocap_quat", "userdata")


def _bucket_ids(ids, size):
    n = len(ids)
    if not n:
        return ids
    capacity = min(size, 1 << (n - 1).bit_length())
    # The extra gather lanes are discarded. Extra scatter lanes are dropped.
    if capacity == n:
        return ids
    xp = jnp if isinstance(ids, jax.Array) else np
    return xp.pad(ids, (0, capacity - n), constant_values=size)


@jax.jit
def _device_row_ids(mask):
    size = mask.shape[0]
    rows = jnp.arange(size, dtype=jnp.int32)
    return jnp.sort(jnp.where(mask, rows, size)), jnp.count_nonzero(mask)


@jax.jit
def _gather_rows(tree, ids):
    return jax.tree.map(lambda value: value[ids], tree)


@partial(jax.jit, static_argnums=1)
def _trim_rows(tree, n):
    return jax.tree.map(lambda value: value[:n], tree)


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


class MjxWorld(FamilyWorldMixin, SimWorld, FuncWorldBasedWorld):
    """SimWorld-facing facade over UniEnv's state holder and the pure MJX world."""

    family_name = "mjx"
    _immutable_state_leaves = True
    capabilities = BACKEND.physics.capabilities
    # SimWorld owns these descriptors before a functional model is compiled.
    backend = JaxComputeBackend
    device = batch_size = world_timestep = world_subtimestep = None

    def compile_pure(self, function):
        # Fuse small derived-sensor operations into one device launch.
        return jax.jit(function)

    def __init__(self, scene, *, num_envs, device=None, seed=None, options=None):
        SimWorld.__init__(self, scene, num_envs=num_envs, device=device, seed=seed, options=options)
        FuncWorldBasedWorld.__init__(self, None)
        self.impl = self.options.get("impl", "jax")
        if self.impl not in ("jax", "warp"):
            raise ValueError("mjx: impl must be 'jax' or 'warp'")
        self._debug_checks = self.options.get("debug_checks", False)
        if type(self._debug_checks) is not bool or (self._debug_checks and self.impl != "warp"):
            raise ValueError("mjx: debug_checks must be a boolean and is only for impl='warp'")
        self._capacity = {k: self.options[k] for k in ("naconmax", "njmax") if k in self.options}
        if self.impl == "jax" and self._capacity:
            raise ValueError("mjx: naconmax and njmax are only for impl='warp'")
        if self.impl == "warp" and device is None:
            device = 'cuda'
        self.device = _device(device)
        if self.impl == "warp" and self.device.platform not in {"gpu", "cuda"}:
            raise ValueError("mjx: impl='warp' requires a CUDA JAX device")
        dt, self._substeps, self._physics_options = physics_options(scene, self.options, BACKEND)
        self.world_subtimestep, self.world_timestep = dt, dt * self._substeps
        if "compilation_cache_dir" in self.options:
            configure_compilation_cache(self.options["compilation_cache_dir"])
        if self.impl == "warp":
            # naconmax is batch-global; any single row can use all slots.
            self._capacity = {"naconmax": 128 * self.batch_size, "njmax": 512, **self._capacity}
        self._contact_requests = set()
        self._host = None
        self._cached = self._space = self._index = None
        self._contact_cache = None
        self._property_nodes = {}

    # WorldEnv checks periods before the scene is compiled. SimWorld already
    # knows the period; the generic adapter would delegate to a not-yet-built model.
    is_control_timestep_compatible = SimWorld.is_control_timestep_compatible

    @property
    def state_space(self):
        if self._space is None:
            raise RuntimeError("mjx: build the scene before reading state_space")
        return self.overlay_controller_space(self._space)

    @property
    def index(self):
        return self._index

    @property
    def native(self):
        return self._spec if self._host is None else (self.func_world.model, self.world_state)

    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: frozenset[Role]) -> None:
        physics_speed.validate_build(scene, physics_assets)  # MJX only has a physics role.
        self._host = self._cached = self._space = self._index = self.world_state = None
        self._contact_cache = None
        self._sensor_motion_readers = {}
        self._spec = new_spec()
        apply_physics_options(self._spec.option, scene, self.world_subtimestep, self._physics_options,
                                     self.options.get("option", {}), BACKEND.name, native=mjx)
        self._parts, self._ordinary, self._slots, _, _, _ = attach_entities(
            self._spec, scene, sample, physics_assets, visual_assets, roles,
            render_only=False, split_slots=self.split_slots, slot_modes=self.slot_modes, backend="mjx",
            record_option=lambda key, item: self._parity.add(item, scope=f"entity/{key}"))
        self._flexes = attach_flexes(self._spec, scene, physics_assets, self._ordinary, sample, 'mjx', False)
        configure_flex(self._spec, self._flexes, self.options)
        self._record_built_assets()

    def _build_spaces(self):
        def make_space(part):
            return entity_state_space(None if part is None else part.ir, self.batch_size, backend=self.backend,
                                      device=self.device, dtype=self._dtype, body_pose=part is not None)

        index = {p.key: p.index for p in self._parts.values()}
        spaces, index, active = build_state_spaces(self, make_space, int_dtype=jnp.int32,
                                                          device=self.device, index=index)
        entities, aliases, choices = dict(self._ordinary), {}, {}
        for name, part in active.items():
            choices[name] = part.choice
            if name in self.split_slots:
                aliases[name] = part.entity
                entities.update((p.entity, p) for p in self._slots[name])
            else:
                entities[name] = part
        for name, flex in self._flexes.items():
            spaces[name] = deformable_state_space(flex.spec, flex.rest, self.batch_size, backend=self.backend,
                                                 device=self.device, dtype=self._dtype)
        self._index = MappingProxyType(index)
        self._space = DictSpace(self.backend, spaces, device=self.device)
        return entities, aliases, choices

    def declare_contact(self, entity, bodies=None, *, partner=None):
        """Request Warp net-force sensors before compiling a functional world.

        The stateful Contact component declares its targets automatically.
        A compiled MJX model cannot add sensors without a full reload.
        """
        partner = contact_partner(entity, partner)
        if partner is not None:
            validate_contact_endpoints("mjx", entity, contact_entity_kinds(self.scene), entity, partner)
        if self.impl != "warp":
            return
        request = (entity, None if bodies is None else tuple(bodies), partner)
        if self.is_built and request not in self._contact_requests:
            raise UnienvSimError("mjx-warp: declare Contact before compiling the world (or before a full reload)")
        self._contact_requests.add(request)

    def _contact_body_names(self):
        names = set()
        for entity, bodies, partner in self._contact_requests:
            if partner is not None:
                continue
            if entity in self.split_slots:
                raise ValueError("mjx: use a qualified slot choice for Contact on a split slot")
            parts = [p for p in self._parts.values() if p.entity == entity]
            if not parts:
                raise ValueError(f"mjx: unknown Contact entity {entity!r}")
            for part in parts:
                if not part.present:
                    continue
                links = {link.name for link in part.ir.links}
                if bodies is not None and not links.issuperset(bodies):
                    raise ValueError(f"mjx: unknown Contact bodies for {entity!r}: {sorted(set(bodies) - links)}")
                names.update(part.body_name(link) for link in (links if bodies is None else bodies))
        return names

    def compile(self) -> None:
        if self.impl == "warp" and "debug_checks" not in self.options:
            self._debug_checks = self.debug
        self._property_nodes.clear()
        prepare_native_drives(self)
        net_force_names = (add_net_contact_sensors(self._spec, self._contact_body_names(),
                                                   self._capacity["naconmax"], constraints=self._capacity["njmax"])
                           if self._contact_requests else ())
        partner_groups = {}
        for request in sorted(self._contact_requests, key=repr):
            entity, bodies, partner = request
            if partner is None:
                continue
            sources = contact_body_names(self._ordinary[entity], bodies)
            targets = contact_body_names(self._ordinary[partner[0]], partner[1])
            partner_groups[request] = add_partner_sensors(self._spec, f"mjx_partner_{len(partner_groups)}", sources, targets)
        if any(names for groups in partner_groups.values() for names in groups):
            size_contact_sensors(self._spec, self._capacity["naconmax"], self._capacity["njmax"])
        host = self._spec.compile()
        if self.impl == "warp":
            warn_warp_contact_conditioning(host, "mjx-warp")
        else:
            # Verbatim MJCF can contain forces not represented by the portable IR.
            nonlinear = np.flatnonzero(np.any(host.jnt_stiffnesspoly, axis=1))
            if nonlinear.size:
                reason = "MJX-JAX does not evaluate nonlinear joint stiffness; use MJX-Warp or MuJoCo"
                items = [JOINT_SPRING_RULES.decide(
                    "physics.mjx.joint_spring.nonlinear", f"joint/{host.joint(int(i)).name or i}",
                    detail=reason, consumer="mjx:physics", role="physics",
                ) for i in nonlinear]
                raise SelectionError(reason, items=items)
        net_forces = tuple((int(host.sensor(name).refid[0]), int(host.sensor(name).adr[0]))
                           for name in net_force_names)
        for p in self._parts.values():
            p.bind(host)
        self._dynamic_properties = dynamic_body_properties(self.scene)
        apply_fixed_properties(self, host)
        self._sampled_property_fields = None if runtime_body_properties_option(self) else self._dynamic_properties
        self._property_writers = BodyProperties.bind_writers(self)
        fields = bind_native_overrides(self, host)
        if self._surface_velocities:
            from unienv_sim_mujoco.surface import enable_surfaces

            enable_surfaces(self, host, fields)
        for prop in batched_body_properties(self.scene, self):
            fields.update(PROPERTY_FIELDS[prop])
        if fields & _CHANGED_INERTIA:
            fields.update(_CONSTANT_OUTPUTS)
        if "geom_solref" in fields:
            fields.add("geom_solimp")
        for flex in self._flexes.values():
            flex.bind(host)
            if flex.equalities:
                fields.add('eq_data')
        try:
            model = (put_checked_model(host, self.device) if self.impl == "jax" else
                     mjx.put_model(host, device=self.device, impl=self.impl))
        except NotImplementedError as exc:
            # An unsupported collision pair (e.g. cylinder/mesh on JAX) is a
            # capability refusal, not a malformed scene. Never switch impls.
            raise unsupported(MODEL_RULES, "physics.mjx.model.unsupported", f"model/{self.impl}",
                              f"mjx: cannot lower composed scene to impl={self.impl!r}: {exc}",
                              consumer="mjx:physics", role="physics") from exc
        except ValueError as exc:
            raise ValueError(f"mjx: cannot lower composed scene to impl={self.impl!r}: {exc}") from exc
        self._dtype = model.qpos0.dtype
        if self._surface_velocities:
            from ._upstream import warp_surface_field

            surface_field = warp_surface_field(model)
            if surface_field is None:
                self._surface_velocities[0]._refuse("requires the verified MJX-Warp geom_surfacevel field")
            for surface in self._surface_velocities:
                surface._bind_model(self, host)
        params = {}
        for key in sorted(fields):
            value = surface_field if key == "geom_surfacevel" else getattr(model, key)
            params[key] = jax.device_put(jnp.broadcast_to(value, (self.batch_size, *value.shape)), self.device)
        self._host = host
        self._uses_direct_restitution = bool(direct_restitution_mask(host.geom_solref, host.geom_solimp).any())
        observe(self, mj, host.opt, "mjx", model.opt)
        entities, aliases, choices = self._build_spaces()
        with jax.default_device(self.device):
            self.func_world = MjxFuncWorld(host, model, self._space, entities, aliases, choices,
                                           params, self.device, self._substeps, batch_size=self.batch_size, capacity=self._capacity,
                                           flexes=self._flexes, contact_sensors=net_forces,
                                           debug_checks=self._debug_checks)
        self.func_world.property_writes = runtime_body_properties_option(self)
        self.func_world.contact_entity_kinds = contact_entity_kinds(self.scene)
        self.func_world.contact_partners = {request: partner_reader(host, groups, self.backend, self.device, self.batch_size)
                                           for request, groups in partner_groups.items()}
        self.func_world.index = self.index
        self.func_world.control_dt = self.scene.control_dt
        self.world_state = self.func_world.initial()
        derived = {item["kind"] for item in self.sensor_selections.values() if item["computed"] == "derived"}
        sensor_fields = {"sensordata"} if host.nsensordata else set()
        if "IMU" in derived:
            sensor_fields.update(("xpos", "xquat", "cvel", "subtree_com"))
        if "JointTorque" in derived:
            sensor_fields.add("qfrc_actuator")
        if "Tactile" in derived:
            sensor_fields.update(("xpos", "xquat"))
        if "ForceTorque" in derived:
            # Input to rne_postconstraint, not the already integrated pose.
            sensor_fields.update(("qacc", "xpos", "xquat", "xmat", "xipos", "subtree_com", "cvel", "cdof", "cdof_dot"))
        sensor_fields.update(self._joint_force_fields())
        self._checkpoint_sensor_fields = tuple(sorted(sensor_fields))
        self._checkpoint_wrench = "ForceTorque" in derived
        self._checkpoint_contact_pos = self._checkpoint_wrench or "Tactile" in derived
        fw = self.func_world

        def rebuild(data, integration, parameters, observed, solver):
            data = data.replace(**integration)
            data = mjx.forward(fw._row_model(data, parameters), data)
            data = data.replace(**integration, **observed)
            return restore_checkpoint_solver_fields(data, solver)

        self._restore_data = jax.jit(jax.vmap(rebuild))
        self._checkpoint = Checkpoint(self)
        self._apply_sample(self.sampled_scene(), None)

    def physics_adapter_decisions(self):
        if not self._uses_direct_restitution:
            return ()
        elliptic = self._host.opt.cone == mj.mjtCone.mjCONE_ELLIPTIC
        if elliptic:
            rule = "physics.mjx.restitution.mapped"
            detail = f"Direct solref at the {self.world_subtimestep:g} s substep ({self.impl}, {self._dtype})"
        else:
            rule = "physics.mjx.restitution.pyramidal"
            if self.impl == "jax":
                detail = ("Pyramidal cone at sliding friction .05: JAX float32 missed 9/72 realistic-inertia impacts "
                          "by more than 0.05 (worst 0.217); float64 matched within .05. Use elliptic for the mapped route.")
            else:
                detail = ("Pyramidal cone matched 72/72 impacts within 0.003 at sliding friction .05; the build-time friction heuristic "
                          "warns about possible float32 Newton conditioning problems. Use elliptic for mapped restitution.")
        return (RESTITUTION_RULES.decide(rule, "physics/restitution", consumer="mjx:physics", role="physics",
                                        detail=detail),)

    def reload(self, *, seed=None, mask=None, **kwargs):
        full = mask is None or not self.is_built
        SimWorld.reload(self, seed=seed, mask=mask, **kwargs)
        # Masked reload flows through the UniEnv adapter from reload_envs. Full
        # reload invalidates node state now; the new functional topology exists
        # only after stage 2 and is installed in compile().
        if full or not len(self.env_ids(mask)):
            self.reload_generation += 1
            self.reload_mask = None if full else mask

    def after_reload(self, *, seed=None, mask=None, **kwargs):
        # Record the fully initialized state only after the core stage-2 writes.
        full = not self.is_built
        SimWorld.after_reload(self, seed=seed, mask=mask, **kwargs)
        if full:
            self.func_world._initial = self.world_state

    def convert_initial_state_array(self, value, space):
        # Keep sampled rows on the host until _packed expands them to the batch shape.
        return np.asarray(value, dtype=space.dtype)

    def write_initial_state(self, ids, mask):
        if isinstance(mask, jax.Array):
            # Core already resolved these rows for sampling; avoid a device-side compact slice.
            mask = np.zeros(self.batch_size, dtype=bool)
            mask[ids] = True
        super().write_initial_state(ids, mask)

    def reset_envs(self, mask: jax.Array | np.ndarray | None = None) -> None:
        FuncWorldBasedWorld.reset(self, mask=self._mask(mask))
        self._cached = None

    def reload_envs(self, sample, mask):
        # Keep build-time overrides and runtime property edits not resampled by the
        # core; reset native solver memory using the functional reload operation.
        template = self.func_world.initial()._replace(parameters=self.world_state.parameters)
        FuncWorldBasedWorld.reload(self, mask=self._mask(mask), template=template)
        self._apply_sample(sample, mask)
        self._cached = None

    def apply_reset_sample(self, sample: SceneSample, mask: jax.Array | np.ndarray | None = None) -> None:
        self._apply_sample(sample, mask)

    def after_reset(self, *, seed=None, mask=None, **kwargs):
        # SimWorld drives canonical reset hooks; skip the generic functional
        # adapter hook because reset_envs already installed the new state.
        SimWorld.after_reset(self, seed=seed, mask=mask, **kwargs)

    def sensor_field(self, key: str) -> jax.Array:
        data = self.world_state.data
        return getattr(data, key)

    def read_mount_motion(self, entity, link):
        key = entity, link
        if key not in self._sensor_motion_readers:
            self._sensor_motion_readers[key] = motion(self, *key)
        return self._sensor_motion_readers[key](self.world_state.data)

    bind_mount_wrench_reader = wrench
    bind_tactile_reader = tactile

    def _can_fold(self):
        return self._target_schedule is None

    def step(self):
        ticks = self._fold_ticks()
        if not ticks:
            return self.world_timestep
        self._cached = self._contact_cache = None
        self._staging_ticks = 0
        schedule = self._target_schedule
        if ticks > 1:
            self.func_world._prepare_warp_capture()
            self.world_state = self.func_world._advance_ticks(self._require_state(), ticks)
            return self.world_timestep
        if schedule is None:
            return FuncWorldBasedWorld.step(self)
        if schedule.device_state is None:
            self.func_world._prepare_warp_capture()
            controls = tuple(control for control, _, _ in schedule.pending)
            commands = tuple((value.astype(self._dtype), k.astype(np.int32)) for _, value, k in schedule.pending)
            inputs = (commands, np.int32(0), np.int32(schedule.ticks))
            schedule.device_state = controls, jax.device_put(inputs, self.device)
        controls, (commands, tick, ticks) = schedule.device_state
        self.world_state, tick = self.func_world._scheduled_tick(
            self._require_state(), controls, commands, tick, ticks)
        schedule.device_state = controls, (commands, tick, ticks)
        return self.world_timestep

    def step_with_targets(self, commands, *, mask=None, fields=()):
        """Low-overhead physics tick with packed targets and full-batch observations.

        Commands are ``(entity, kind, values, actuator_ids)``. Packed values
        must match the mask; numeric contents are trusted. This is a physics method:
        it does not run environment nodes or recorder hooks.
        """
        if self._target_schedule is not None:
            raise RuntimeError("Use step(), not step_with_targets(), with staged targets")
        self._staging_ticks = 0
        rows = self._row_ids(mask)
        fields = tuple(tuple(field) for field in fields)
        for entity, key in fields:
            self.func_world.state_space[entity][key]
        controls, targets = [], []
        for entity, kind, values, actuator_ids in commands:
            if kind not in f.ACTUATOR_TARGET_FIELDS:
                raise ValueError(f"mjx: unknown actuator kind {kind!r}")
            _, ids = self.func_world.actuator_indices(entity, kind, actuator_ids)
            values = self._packed(values, rows, (len(ids),), self._dtype)
            controls.append((entity, kind, tuple(ids)))
            targets.append(values)
        write_mask = None if len(rows) == self.batch_size else self._mask(mask)
        state, dt, observation = self.func_world.step_with_targets(
            self._require_state(), tuple(controls), tuple(targets), mask=write_mask, fields=fields)
        self.world_state = state
        self._cached = self._contact_cache = None
        return dt, observation

    def _mask(self, mask):
        if mask is None:
            return None
        flag = self.backend.asarray(mask, device=self.device)
        if flag.shape != (self.batch_size,) or flag.dtype != jnp.bool_:
            raise ValueError(f"mjx: expected boolean mask of shape ({self.batch_size},)")
        return flag

    def _row_ids(self, mask):
        if not isinstance(mask, jax.Array):
            return self.env_ids(mask)
        flag = self._mask(mask)
        # A compact result has a data-dependent shape. Only its cardinality
        # crosses to Python; the mask and actual row indices stay on device.
        indices, count = _device_row_ids(flag)
        return indices[:int(count)]

    def state(self, mask: jax.Array | np.ndarray | None = None, *, include_native: bool = False) -> StateDict:
        ids = self._row_ids(mask) if mask is not None else None
        state = self._require_state()
        if self._cached is None or self._cached[0] is not state:
            self._cached = state, self.func_world.state(state)
        result = self._cached[1]
        if ids is not None and len(ids) != self.batch_size:
            result = self._gather_packed(result, ids)
        result = self.overlay_controller_state(result, mask, rows=ids)
        return {**result, **self._native_state_rows(ids)} if include_native else result

    def _gather_packed(self, tree, ids):
        if not len(ids):
            return _trim_rows(tree, 0)
        padded = _bucket_ids(ids, self.batch_size)
        gathered = _gather_rows(tree, jax.device_put(padded, self.device))
        return gathered if len(padded) == len(ids) else _trim_rows(gathered, len(ids))

    def _packed(self, values, row_ids, shape, dtype):
        host = (len(row_ids) != self.batch_size and isinstance(values, np.ndarray)
                and isinstance(row_ids, np.ndarray))
        value = values if host else self.backend.asarray(values, dtype=dtype, device=self.device)
        if value.shape != (len(row_ids), *shape):
            raise ValueError(f"mjx: expected packed shape {(len(row_ids), *shape)}, got {value.shape}")
        if host:
            full = np.zeros((self.batch_size, *shape), dtype=dtype)
            full[row_ids] = value
            return self.backend.asarray(full, dtype=dtype, device=self.device)
        if len(row_ids) != self.batch_size:
            value = jnp.zeros_like(value, shape=(self.batch_size, *shape)).at[row_ids].set(value)
        return value

    def _part(self, name):
        fw = self.func_world
        return fw.entities[fw.aliases.get(name, name)]

    def _require_checkpoint(self):
        detail = "impl='warp' exposes canonical state only; its contact solver buffers are batch-global"
        self._require_native_state(detail if self.impl == "warp" else None)

    @property
    def native_state_space(self):
        self._require_checkpoint()
        return self._checkpoint.space({**self._checkpoint_payload(), "controllers": self.native_controller_arrays()})

    def native_state(self, mask=None):
        return self._native_state_rows(self._row_ids(mask) if mask is not None else None)

    def _native_state_rows(self, ids):
        self._require_checkpoint()
        payload = self._checkpoint_payload()
        if ids is not None and len(ids) != self.batch_size:
            payload = self._gather_packed(payload, ids)
        # Immutable JAX arrays are safe snapshots until a later state replaces them.
        return self._checkpoint.pack({**payload, "controllers": self.native_controller_arrays(rows=ids)})

    def _checkpoint_payload(self):
        state = self._require_state()
        integration = {k: value for k in _INTEGRATION if (value := getattr(state.data, k)).size}
        return {"integration": integration, "parameters": state.parameters, "inactive": state.inactive,
                "contact_valid": state.contact_valid,
                "sensor_inputs": {k: data_field(state.data, k) for k in self._checkpoint_sensor_fields},
                "last_solve": checkpoint_solver_fields(state.data, position=self._checkpoint_contact_pos,
                                                       wrench=self._checkpoint_wrench,
                                                       friction=self.func_world.model.opt.cone == mjx.ConeType.PYRAMIDAL)}

    def write_native_state(self, fields, mask=None):
        self._require_checkpoint()
        ids = self._row_ids(mask)
        state = self._require_state()
        layout = {**self._checkpoint_payload(), "controllers": self.native_controller_arrays()}
        native = self._checkpoint.validate(fields, len(ids), layout, lambda value, _: jax.device_put(value, self.device))
        commit = self.stage_native_controller_write(native.pop("controllers"), mask, rows=ids)
        if not len(ids):
            return
        if len(ids) == self.batch_size:
            data = self._restore_data(state.data, native["integration"], native["parameters"],
                                      native["sensor_inputs"], native["last_solve"])
            self.world_state = state._replace(data=data, parameters=native["parameters"], inactive=native["inactive"],
                                              contact_valid=native["contact_valid"])
        else:
            padded = _bucket_ids(ids, self.batch_size)
            ids_device = jax.device_put(padded, self.device)
            # Repeating the last valid row makes all forward lanes valid (zero
            # quaternions/parameters would not be). Padding scatters out of bounds.
            if len(padded) != len(ids):
                lanes = jax.device_put(np.minimum(np.arange(len(padded)), len(ids) - 1), self.device)
                native = _gather_rows(native, lanes)
            data = self._restore_data(_gather_rows(state.data, ids_device), native["integration"], native["parameters"],
                                      native["sensor_inputs"], native["last_solve"])
            updates = state._replace(data=data, parameters=native["parameters"], inactive=native["inactive"],
                                     contact_valid=native["contact_valid"])
            self.world_state = _scatter_rows(state, updates, ids_device)
        self._cached = self._contact_cache = None
        commit()

    def write_state(self, fields: StateDict, mask: jax.Array | np.ndarray | None = None) -> None:
        if f.NATIVE in fields:
            self.write_native_state({f.NATIVE: fields[f.NATIVE]}, mask)
            return
        ids = self._row_ids(mask)
        if not len(ids):
            return
        fields, commit = self.stage_controller_write(fields, mask, rows=ids)
        updates = {}
        for name, values in fields.items():
            patch = {}
            for k, v in values.items():
                leaf = self._space[name][k]
                if k in f.OPTIONAL_FIELDS:
                    continue
                if k in (f.SLOT_CHOICE, f.ACTIVE):
                    # A portable snapshot can echo reload topology, but cannot alter it.
                    arr = self.backend.asarray(v, device=self.device)
                    validate_slot_rows(arr, (len(ids),), backend=self.backend, name=name, activity=k == f.ACTIVE)
                    if k == f.SLOT_CHOICE:
                        self.check_reload_choice(name, v)
                    continue
                value = self._packed(v, ids, leaf.shape[1:], leaf.dtype)
                patch[k] = value
            if patch:
                updates[name] = patch
        if updates:
            self.world_state = self.func_world.write_state(self._require_state(), updates, self._mask(mask))
            self._cached = None
        commit()

    def set_actuator_targets(self, entity: str, kind: ActuatorTargetKind, values: jax.Array | np.ndarray,
                             actuator_ids: Sequence[int] | None = None, mask: jax.Array | np.ndarray | None = None) -> None:
        if kind not in f.ACTUATOR_TARGET_FIELDS:
            raise ValueError(f"mjx: unknown actuator kind {kind!r}")
        rows = self._row_ids(mask)
        _, ids = self.func_world.actuator_indices(entity, kind, actuator_ids)
        value = self._packed(values, rows, (len(ids),), self._dtype)
        if len(rows) and len(ids):
            self.world_state = self.func_world.set_actuator_targets(self._require_state(), entity, kind, value,
                                                                  tuple(ids), self._mask(mask))
            self._cached = None

    def bind_deformable_attachments(self, mask=None):
        ids = self._row_ids(mask)
        if not len(ids):
            return
        from unienv_sim.state.kinematics import rotate

        state = self.state(mask)
        writes = []
        for name, flex in self._flexes.items():
            for vertex, entity, link, eq in flex.equalities:
                part = self._ordinary[entity]
                pose = state[entity][f.BODY_POSE][:, part.index.body_names.index(link)]
                inverse = pose[:, 3:] * jnp.array([1., -1., -1., -1.])
                offset = rotate(inverse, state[name][f.VERTEX_POS][:, vertex] - pose[:, :3], self.backend)
                writes.append(('eq_data', (eq, slice(3, 6)), offset))
        self._edit_parameters(writes, ids, mask)

    def _apply_sample(self, sample, mask):
        ids = sample.env_ids
        writes = []
        host = self._host
        for p, prop, sampled in iter_sampled_properties(self, sample, fields=self._sampled_property_fields):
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
                target = [b for b in bids if len(body_contact_geoms(host, b))]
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
        result = put_properties(self._require_state(), packed, selected)
        if any(name in _CHANGED_INERTIA for name, _, _ in writes):
            params = self.func_world._update_constants(result.parameters, selected)
            result = result._replace(parameters=params)
        self.world_state = result
        self._uses_direct_restitution |= any(name == "geom_solref" for name, _, _ in writes)
        self._cached = None

    def close(self) -> None:
        self._property_nodes.clear()
        SimWorld.close(self)
        self._cached = self.world_state = self.func_world = self._spec = self._host = None
        self._contact_cache = None
