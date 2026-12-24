"""The physics role: a UniEnv ``World`` that is the handler of one simulator.

``SimWorld`` implements UniEnv's World lifecycle (reload, reload_stage2, after_reload, reset,
after_reset, step) on top of a small set of backend hooks, and owns everything that must live in
one place: the simulator, canonical <-> native index maps, cache invalidation after a state write,
reset masks and both reload stages. Nothing else writes simulator state.

Backend authors implement:
- ``build``: add the scene's entities (not compiled yet). Called on every full reload.
- ``compile``: compile / start the simulation. Called in after_reload.
- ``step``, ``state``, ``state_space``, ``write_state``, ``set_actuator_targets``, ``index``, ``native``.
Optional: ``prepare`` (reload stage 2, e.g. spawn and clone before starting), ``reset_envs``
(clear transient solver state), ``reload_envs`` (masked reload, with the ``masked_reload`` capability),
``seed_rng``, ``apply_reset_sample``, ``bind_deformable_attachments`` and ``park_slot_choice``.

The core does the rest: it samples the scene per environment, writes the sampled initial states
through ``write_state`` after compile and on every reset, parks inactive slot choices, and checks
capabilities before any simulator is imported.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from dataclasses import replace
from typing import TYPE_CHECKING, Any, FrozenSet, Literal, Mapping, Optional, Sequence

import numpy as np
from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import DictSpace
from unienv_interface.utils.control_util import is_integer_multiple
from unienv_interface.world import World

from ..assets.asset import Assets
from ..errors import SelectionError, unsupported
from ..scene.sample import SceneSample, SceneSampler, mask_ids
from ..scene.spec import ObjectSlot, SceneSpec
from ..state import fields as f
from ..state.fields import StateDict
from ..state.kinematics import body_poses_from_joints
from ..state.layout import (
    slot_asset_key,
    slot_entity,
)
from ..viz.api import Viz
from .build_report import (
    WORLD_RULES,
    BuildReport,
    _physics_build_evidence,
    _plan_deformables,
    _record_asset_decisions,
    _record_build_decisions,
    asset_report,
    build_report,
)
from ._controller_state import ControllerState
from ._target_schedule import PositionRamps, TargetSchedule, interpolation_plan
from ._initial_state import sampled_slot_fields, write_initial_state
from .native_elements import apply_native, bind_native
from .plans import NativePlan, PhysicsPlan, RenderInputs, Role, _renderer_native_report
from ._recording_state import RecordingState
from .capabilities import PhysicsCapabilities, resolve_slot_modes
from .contact_pairs import ContactPairsReading, PairReader
from .index import IndexMaps, NativeBinding, _native_binding_row, _native_binding_unavailable

if TYPE_CHECKING:
    from ..assets.ir import AssetIR


ActuatorTargetKind = Literal["position", "velocity", "effort"]


_LOG = logging.getLogger("unienv_sim.build")


class _ControlInterval:
    """Reusable marker for the staging window, not an allocation per control step."""

    def __init__(self, world, ticks, fold):
        self.world = world
        self.ticks, self.fold = ticks, fold

    def __enter__(self):
        world = self.world
        self.previous_ticks = world._staging_ticks
        self.previous_schedule = world._target_schedule
        self.previous_group = world._fold_group
        if world._suctions:
            self.previous_cup = world._suction_period, world._suction_tick
            world._suction_period, world._suction_tick = self.ticks, 0
        world._fold_group = self if self.fold and self.ticks > 1 else None
        self.position = 0
        world._begin_target_period(self.ticks)

    def __exit__(self, exc_type, exc, tb):
        world = self.world
        schedule = world._target_schedule
        try:
            if (schedule is not None and exc_type is None and schedule.events
                    and not world.capabilities.tick_scheduled_targets and not world.hosted_physics):
                schedule.apply(world, self.ticks)
        finally:
            world._target_schedule = self.previous_schedule
            world._staging_ticks = self.previous_ticks
            world._fold_group = self.previous_group
            if world._suctions:
                world._suction_period, world._suction_tick = self.previous_cup


class SimWorld(World, RenderInputs, RecordingState, ABC):
    """A simulator in the physics role. ``batch_size`` is the number of environments; arrays are on
    ``backend`` / ``device``. ``world_timestep`` is set by the backend (its physics step times its
    substeps) and must divide ``scene.control_dt``."""

    capabilities: PhysicsCapabilities
    scene: SceneSpec
    sampler: SceneSampler
    #: The roles this instance plays in the current pairing ({"physics"} or {"physics", "render"}).
    roles: FrozenSet[Role]
    #: Set by make_world: the render pipeline cameras go through.
    render_pipeline: Any = None
    hosted_physics = False
    backend = NumpyComputeBackend
    viz: Viz

    def __init__(self, scene: SceneSpec, *, num_envs: int, device: Any = None,
                 seed: Optional[int] = None, options: Optional[Mapping[str, Any]] = None,
                 backend_name: str | None = None):
        """``options`` are this backend's section of ``scene.physics.backends`` merged with make_world's
        ``options``; unknown keys must raise."""
        self._world_debug = self._debug_from_env()
        self.scene = scene
        self.sampler = SceneSampler(scene, num_envs, seed)
        self.batch_size = num_envs
        self.device = device
        self.options = dict(options or {})
        # Plugins may choose a different backend or an integral physics substep.
        self.world_timestep = scene.control_dt
        self.viz = Viz(num_envs, camera_debug=any("rgb_debug" in cam.outputs for cam in scene.cameras))
        self._init_render_plan(backend_name or type(self).__name__, frozenset({"physics"}))
        caps = getattr(self, "capabilities", PhysicsCapabilities())
        self._set_physics_plan(PhysicsPlan(self.backend_name, self.roles, caps,
                                           resolve_slot_modes(scene, caps, type(self).__name__)))
        self._upstream_versions = {}
        self._built_asset_irs = {}
        self._built_asset_scales = {}
        self._scene_values = {}
        self._sensor_choices = {}
        self._surface_velocities = []
        self._suctions = []
        self._suction_period = 1
        self._suction_tick = 0
        self._compiled = False
        self._pending = None
        self._controller_state = ControllerState(self)
        self._parity = BuildReport()

    @staticmethod
    def _debug_from_env():
        return os.environ.get("UNIENV_SIM_DEBUG", "").lower() in ("1", "true", "yes")

    @property
    def debug(self) -> bool:
        """Whether to run extra checks that may synchronize the device."""
        return self._world_debug

    @property
    def physics_plan(self) -> PhysicsPlan:
        return self._physics_plan

    @property
    def native_inputs(self) -> NativePlan:
        if self.render_plan.native is not None:
            return self.render_plan.native
        return self.physics_plan.native if hasattr(self, "_physics_plan") else super().native_inputs

    def compile_pure(self, function):
        """Optionally compile an array-only callable for this backend's compute device."""
        return function

    def adopt(self, plan: PhysicsPlan, *, check_timestep: bool = False) -> None:
        """Accept the resolved physics inputs without building native resources."""
        self.configure(replace(self.render_plan, backend_name=plan.backend_name, roles=plan.roles))
        if getattr(self, "capabilities", None) != plan.capabilities:
            self.capabilities = plan.capabilities
        self._set_physics_plan(plan)
        if check_timestep and (self.world_timestep is None or not np.isfinite(self.world_timestep)
                               or self.world_timestep <= 0
                               or not is_integer_multiple(self.scene.control_dt, self.world_timestep)):
            raise unsupported(WORLD_RULES, "world.timestep.unsupported", "world/timestep",
                              f"Backend {plan.backend_name!r} timestep {self.world_timestep} does not divide {self.scene.control_dt}",
                              consumer=plan.backend_name, role="physics")

    def _set_physics_plan(self, plan):
        self._physics_plan = plan
        # Genesis also uses this class as a stand-alone renderer, and its
        # build method still assigns these public role inputs without a physics plan.
        self.physics_assets, self.visual_assets = plan.physics_assets, plan.visual_assets
        self.sampler.configure(slot_modes=plan.slot_modes, asset_overrides=plan.asset_overrides,
                               root_offsets={name: j.origin for name, j in plan.root_attachments.items()})
        self.configure_slot_layouts(plan.split_slots)

    @property
    def slot_specs(self) -> Mapping[str, ObjectSlot]:
        """Scene slot specs indexed by name; treat this mapping as read-only."""
        return self._slots_by_name

    @property
    def slot_modes(self):
        return self.physics_plan.slot_modes

    def _adopt_ledger(self, ledger):
        self._parity = ledger
        self._plan_deformables()

    def _adopt_client_inputs(self, viz, sensor_choices):
        viz._camera_debug = self.viz._camera_debug
        viz._enabled |= viz._camera_debug
        self.viz = viz
        self._sensor_choices = sensor_choices

    @property
    def sensor_selections(self):
        """Resolved sensor configurations keyed by node name; do not mutate them."""
        return self._sensor_choices

    def _begin_host_build(self):
        self._parity.begin()
        self._native_objects = {}
        self._compiled = False

    def env_ids(self, mask: Any) -> np.ndarray:
        """Return global row indices in ascending order for the selected mask."""
        if mask is not None and self.backend.is_backendarray(mask):
            mask = self.backend.to_numpy(mask)
        return mask_ids(mask, self.batch_size)

    def _row_ids(self, mask):
        """Packed indices for array operations (adapters may keep them on device)."""
        return self.env_ids(mask)

    def _sample(self, phase, seed, ids, *, previous=None):
        from ._stains import reset_masks

        if seed is not None and len(ids):
            self.sampler._reseed(seed, ids)
        mask = np.zeros(self.batch_size, dtype=bool)
        mask[ids] = True
        sample = self.sampler.sample(phase, mask)
        if phase == "reset":
            self._validate_reset_sample(sample)
        if self.render_pipeline is not None:
            self.render_pipeline._preserve_runtime(sample, self._scene_values if previous is None else previous)
            self.render_pipeline._resampled_lighting(sample)

        def merge(full, update):
            for key, value in update.items():
                if isinstance(value, Mapping):
                    merge(full.setdefault(key, {}), value)
                elif len(ids) == self.batch_size:
                    full[key] = value.copy()
                else:
                    previous = full[key]
                    if previous.shape[1:] != value.shape[1:]:
                        raise ValueError(f"Sampled field {key!r} changed shape across resets")
                    dtype = np.result_type(previous.dtype, value.dtype)
                    if previous.dtype != dtype:
                        full[key] = previous.astype(dtype)
                    full[key][ids] = value

        merge(self._scene_values, sample.values)
        reset_masks(self, None if phase == "build" else ids)
        return sample

    def _seed_simulator(self, ids, *, mask, fresh_build=False, explicit_seed=False):
        if not (fresh_build or explicit_seed):
            return
        mode = self.capabilities.seeding
        if mode == "per_env":
            self.seed_rng(self.sampler.env_seeds(ids), mask=mask)
        elif mode == "global" and fresh_build:
            self.seed_rng(self.sampler.global_seed)

    # ------------------------------------------------------------ lifecycle (implemented by the core)
    asset_report = asset_report
    _plan_deformables = _plan_deformables
    _physics_build_evidence = _physics_build_evidence
    _record_asset_decisions = _record_asset_decisions
    _record_build_decisions = _record_build_decisions
    build_report = build_report

    _linear_targets = ()
    _target_ramps = None
    _target_schedule = None
    _staging_ticks = 0  # writable only between interval entry and the first tick
    _control_scope = None
    _fold_group = None

    def _can_fold(self):
        return False

    def _begin_suction(self):
        if self._suction_tick == 0:
            for cup in self._suctions:
                cup._before()

    def _end_suction(self, ticks=1):
        self._suction_tick = (self._suction_tick + ticks) % self._suction_period
        if self._suction_tick == 0:
            for cup in self._suctions:
                cup._after()

    def _fold_ticks(self):
        # One control interval can span several node updates. Recheck after
        # each update's pre-step hooks; only the first call runs the group.
        group = self._fold_group
        if group is None:
            return 1
        first = group.position == 0
        if first:
            group.folded = self._can_fold()
        group.position = (group.position + 1) % group.ticks
        if not group.folded:
            return 1
        return group.ticks if first else 0

    def _make_position_ramp(self, entity, cache):
        return PositionRamps(cache)

    def _begin_target_period(self, ticks):
        # A control step can contain several node updates. Each starts a new
        # schedule, even without writes: a previous ramp may still be running.
        self._staging_ticks = ticks
        self._target_schedule = TargetSchedule(ticks) if self._linear_targets else None

    def _finish_target_tick(self, schedule):
        schedule.tick += 1
        if schedule.tick == schedule.ticks:
            if schedule.device_state is None and (schedule.events or schedule.ramps):
                schedule.apply(self, schedule.tick)
            if self._linear_targets:
                self._begin_target_period(schedule.ticks)

    def control_interval(self, ticks, dt, *, defer_targets=False, return_state=False, fold=False):
        """Scope consecutive physics ticks and any staged actuator switches."""
        if type(ticks) is not int or ticks < 1:
            raise ValueError("Expected a positive tick count")
        if self._staging_ticks or self._target_schedule is not None or self._fold_group is not None:
            return _ControlInterval(self, ticks, fold)  # preserve outer staging on nesting
        scope = self._control_scope
        if scope is None or scope.ticks != ticks or scope.fold != fold:
            self._control_scope = _ControlInterval(self, ticks, fold)
        return self._control_scope

    def stage_targets(self, actuators, values, *, switch_tick):
        """Schedule ``(entity, kind, actuator_ids)`` before stepping a control interval.

        Both arrays are (batch, selected actuators). Integer tick zero switches
        before the first step; ``ticks`` switches immediately after the last.
        Each selected actuator can be staged once per interval.
        """
        if not self._staging_ticks:
            raise RuntimeError("Stage targets before the first physics tick of an active control_interval")
        schedule = self._target_schedule or TargetSchedule(self._staging_ticks)
        schedule.stage(self, actuators, values, switch_tick)
        self._target_schedule = schedule

    def reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Full reload samples all fields and calls build; masked reload calls reload_envs."""
        full = mask is None or not self._compiled
        ids = self.env_ids(mask)
        if self._pair_reader is not None:
            self._pair_reader.flush_overflow(None if full else ids)
        if self.viz.enabled:
            self.viz.end_frame()
        if full:
            self._target_ramps = None
            self._parity.begin()
            self._compiled = False
            self._native_objects = {}
            for row in self.native_inputs.report.values():
                if row["status"] == "built":
                    row["status"] = "pending"
            previous, self._scene_values = self._scene_values, {}
            self._controller_state = ControllerState(self)
            # UniEnv can mask observations on the first reset; the first build still needs all envs.
            sample = self._sample("build", seed, self.env_ids(None), previous=previous)
            self._pending = (True, sample, None)
            self._seed_simulator(sample.env_ids, mask=None, fresh_build=True)
            self.build(self.scene, sample, self.physics_assets, self.visual_assets, self.roles)
            if self.render_pipeline is not None:
                self.render_pipeline._build(sample)
        elif len(ids):
            self._parity.status = "building"
            self._parity.failure = None
            if not self.capabilities.masked_reload:
                raise unsupported(WORLD_RULES, "world.reload.unsupported", "world/reload",
                                  "This physics backend does not support masked reload",
                                  consumer=f"{self.backend_name}:physics", role="physics")
            sample = self._sample("reload", seed, ids)
            self._pending = (False, sample, mask)
            self._seed_simulator(ids, mask=mask, explicit_seed=seed is not None)
            self.reload_envs(sample, mask)
        else:
            self._pending = (False, SceneSample("reload", ids, {}), mask)

    def reload_stage2(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Calls prepare before nodes edit the built, not yet compiled scene."""
        if self._pending is not None:
            _, sample, effective_mask = self._pending
            if len(sample.env_ids):
                self.prepare(mask=effective_mask)

    def after_reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Compile after a full reload, then write the sampled initial state."""
        if self._pending is None:
            raise RuntimeError("Call reload() before after_reload()")
        full, sample, effective_mask = self._pending
        if full:
            self._compile_stage()
            if self.render_pipeline is not None:
                self.render_pipeline.check()
        if len(sample.env_ids):
            if not (full and self.hosted_physics):
                self.write_initial_state(sample.env_ids, effective_mask)
            if not full and self.render_pipeline is not None:
                self.render_pipeline._update_scene(sample, effective_mask)
        self._pending = None
        self._finish_build(full=full)
        if full and _LOG.isEnabledFor(logging.INFO) and not getattr(self, "_fallback_summary_logged", False):
            if items := self._parity.counted_fallbacks():
                _LOG.info("Build fallbacks (%d): %s", len(items), "; ".join(f"{item.consumer}: {item}" for item in items))
                self._fallback_summary_logged = True

    def _compile_stage(self):
        contributions = apply_native(self)
        self.compile()
        self._native_objects = bind_native(self, contributions)

    def _finish_build(self, *, full=True):
        self._compiled = True
        if full:
            self._native_build_generation = object()
            self._linear_targets = interpolation_plan(self)
            self._target_ramps = {}
        items = self._record_build_decisions(full=full)
        self._parity.status = "built"
        return items

    def reset(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Reset selected envs from the retained initial scene and freshly sampled reset fields."""
        if not self._compiled:
            raise RuntimeError("Build the world through reload() before calling reset() directly")
        if self.viz.enabled:
            self.viz.end_frame()
        ids = self.env_ids(mask)
        if self._pair_reader is not None:
            self._pair_reader.flush_overflow(None if mask is None else ids)
        if len(ids):
            sample = self._sample("reset", seed, ids)
            self._seed_simulator(ids, mask=mask, explicit_seed=seed is not None)
            self.reset_envs(mask=mask)
            self.apply_reset_sample(sample, mask=mask)
            self.write_initial_state(ids, mask)
            if self.render_pipeline is not None:
                self.render_pipeline._update_scene(sample, mask)

    def native_element(self, name: str):
        """Handle built for a matching native element; rebuilt on full reload."""
        if not self._compiled:
            raise RuntimeError("Native elements are available only after the world is built")
        if name in self._native_objects:
            return self._native_objects[name]
        if self.render_pipeline is not None:
            for renderer, _ in self.render_pipeline._split_renderers():
                if name in _renderer_native_report(renderer):
                    return renderer.native_element(name)
        if name in self.native_inputs.report:
            raise KeyError(f"Native element {name!r} was ignored for backend {self.backend_name!r}")
        raise KeyError(f"No native element {name!r}")

    def deformable_build_evidence(self, entity):
        """Return extra provenance and typed decisions for a compiled deformable."""
        return {}, ()

    def physics_adapter_decisions(self):
        """Yield typed decisions that describe the adapter's applied physics paths."""
        return ()

    def sampled_scene(self, mask: Any = None) -> SceneSample:
        """A concrete snapshot of the current scene, including values retained from earlier phases.

        This is useful to reload_envs implementations that rebuild from scratch even
        when some fields were not redrawn. Returned NumPy arrays are in env order.
        """
        ids = self.env_ids(mask)

        def pack(tree):
            return {key: pack(value) if isinstance(value, Mapping) else value[ids]
                    for key, value in tree.items()}

        return SceneSample("build", ids, pack(self._scene_values))

    def sampled_splat_poses(self, rows=None):
        """Current world-space splat poses in the requested global row order."""
        index = slice(None) if rows is None else rows
        return {spec.name: self._scene_values[spec.name]["pose"][index] for spec in self.scene.splats}

    def sampled_overrides(self, sample: SceneSample, asset_key: str):
        """Yield canonical bindings and packed draws for a built asset, including slot choices."""
        if not self.physics_plan.override_bindings.get(asset_key):
            return
        values = sample.values.get(asset_key, {})
        if "/" in asset_key and not values:
            slot, choice = asset_key.split("/", 1)
            values = sample.values.get(slot, {}).get("choices", {}).get(choice, {})
        if "overrides" in values:
            for binding in self.physics_plan.override_bindings[asset_key]:
                yield binding, binding.value(values["overrides"])

    def configure_slot_layouts(self, split: frozenset[str], *, slots: Sequence[ObjectSlot] | None = None) -> None:
        """Index authored slot specs and split variants for the current scene."""
        slots = self.scene.slots if slots is None else slots
        self._slots_by_name = {slot.name: slot for slot in slots}
        self.split_slots = split
        self._variant_assets = {slot_entity(s.name, obj.name): slot_asset_key(s.name, obj.name)
                                for s in slots if s.name in split for obj in s.choices}

    def convert_initial_state_array(self, value, space):
        """Convert sampled reset values to the adapter's device and native-facing dtype."""
        return self.backend.asarray(value, dtype=space.dtype, device=self.device)

    write_initial_state = write_initial_state

    def _parking_pose(self, slot, choice):
        # Also needed before state spaces exist, when sizing contact buffers.
        slot_index = tuple(self.slot_modes).index(slot)
        return (1e6 * (choice + 1), 1e6 * (slot_index + 1), -1e6, 1, 0, 0, 0)

    def slot_parking_pose(self, slot, choice, nrows):
        """Return batched off-scene poses for an inactive slot choice."""
        pose = self._parking_pose(slot, choice)
        return self.backend.asarray(np.broadcast_to(pose, (nrows, 7)), device=self.device,
                                    dtype=self.state_space[slot][f.ROOT_POSE].dtype)

    def _park_templates(self, report=None):
        """One initial pose map per sampled park assignment, row zero last.

        Keep the rest of the contact-sizing template at row zero. Probe actual
        assignments, not the Cartesian product or all choices piled together.
        """
        for _, poses in self._initial_templates(report):
            yield poses

    def _initial_templates(self, report, *, joints=None):
        """First occurrence of each park layout and optional joint assignment.

        The optional last joint row is the reference posture paired with row
        zero's choices. Deduplicate it with the samples *before* capping.
        """
        from ..state.kinematics import compose_pose

        slots = [slot for slot in self.scene.slots if self.slot_modes[slot.name] in ("park", "native")]
        draws = [self._scene_values[slot.name] for slot in slots]
        columns = [v["choice"] for v in draws]
        if joints is not None:
            columns = [np.append(c, c[0]) for c in columns] + [joints]
        if not columns:
            return
        _, first, inverse = np.unique(np.column_stack(columns), axis=0, return_index=True, return_inverse=True)
        # A large multi-slot batch can have thousands of distinct layouts.
        # Bound the number of forwards, deterministically including row zero;
        # normal capacity headroom and runtime overflow reporting still apply.
        rows = np.sort(first)
        if len(rows) > 256:
            rows = rows[np.linspace(0, len(rows) - 1, 256, dtype=int)]
            if joints is not None:
                # Always include the reference, even when it equals an
                # ordinary sample that the stride would otherwise skip.
                ref = first[inverse.ravel()[-1]]
                if ref not in rows:
                    rows[-1] = ref
        if report is not None:
            if slots:
                report.update(park_assignments_sampled=len(rows), park_assignments_total=len(first))
            if joints is not None:
                report.update(initial_assignments_sampled=len(rows), initial_assignments_total=len(first))
        # MJWarp reuses the last forward pass for its row-zero template.
        for index in reversed(rows):
            row = 0 if index == self.batch_size else index
            poses = {}
            for slot, values in zip(slots, draws, strict=True):
                for i, obj in enumerate(slot.choices):
                    key = slot_asset_key(slot.name, obj.name)
                    if i == values["choice"][row]:
                        poses[key] = compose_pose(values["pose"][row], values["choices"][obj.name]["pose"][row])
                    else:
                        poses[key] = self._parking_pose(slot.name, i)
            yield index, poses

    @property
    def is_built(self):
        """Whether the current simulator build completed."""
        return self._compiled

    def adopt_scene_sample(self, sample: SceneSample) -> None:
        """Install an already retained complete scene sample without drawing again."""
        self._scene_values = sample.values

    @property
    def built_asset_scales(self) -> Mapping[str, float]:
        """Scalars realized by the native build, keyed by canonical asset key."""
        return self._built_asset_scales

    def record_built_assets(self, irs: dict[str, AssetIR], scales: dict[str, float]) -> None:
        """Install the effective canonical geometry and scales of the current build."""
        self._built_asset_irs, self._built_asset_scales = irs, scales

    def record_built_asset_ir(self, key: str, ir: AssetIR) -> None:
        """Record or update the effective canonical geometry for one built asset."""
        self._built_asset_irs[key] = ir

    @property
    def scene_sample_token(self):
        """An opaque identity for the current build sample; compare with ``is``."""
        return self._scene_values

    def has_built_asset_override(self, entity):
        """Whether the native build supplied an effective IR for this asset key."""
        return entity in self._built_asset_irs

    def asset_ir(self, entity: str):
        """Canonical IR (including build-time instance scale where supported), for an entity or ``slot/choice``.

        The unqualified slot name returns the first variant, representative of the
        shared state schema. Use the qualified name for that variant's geometry.
        """
        if entity in self._slots_by_name:
            if entity in self.split_slots:
                raise ValueError(f"Slot {entity!r} is a root alias; use a qualified choice for its IR")
            entity = slot_asset_key(entity, self._slots_by_name[entity].choices[0].name)
        key = self._variant_assets.get(entity, entity)
        return self._built_asset_irs[key] if key in self._built_asset_irs else self.physics_assets[key].ir

    def _eef_solver_ir(self, ir: AssetIR) -> AssetIR:
        """Expose lowered backend constraints to IK setup without changing the canonical asset."""
        if (hook := self.physics_plan.eef_solver_ir) is None:
            return ir
        from ..plugins.registry import load_symbol

        return load_symbol(hook)(ir)

    def rest_geometry(self, entity: str):
        """Immutable canonical vertices and elements of a deformable or particle entity."""
        from ..assets.deformables import rest_geometry

        spec = next((spec for spec in self.scene.deformables if spec.name == entity), None)
        if spec is None:
            raise KeyError(f"No deformable entity {entity!r}")
        return rest_geometry(self.asset_ir(entity), spec.representation)

    def body_poses(self, entity: str, state: Optional[StateDict] = None):
        """Link poses from an existing snapshot, falling back to batched FK when absent."""
        if state is None:
            state = self.state()
        values = state[entity]
        if f.BODY_POSE in values:
            return values[f.BODY_POSE]
        root, joints = values[f.ROOT_POSE], values.get(f.JOINT_POS)

        def fk(ir):
            return body_poses_from_joints(ir, root, joints, backend=self.backend, device=self.device)

        if entity in self.split_slots:
            return root[:, None, :]
        ir = self.asset_ir(entity)
        if entity not in self.slot_modes:
            return fk(ir)
        if len(ir.links) == 1:
            return root[:, None, :]
        poses = fk(ir)
        for i, choice in enumerate(self._slots_by_name[entity].choices[1:], 1):
            match = (values[f.SLOT_CHOICE] == i)[:, None, None]
            poses = self.backend.where(match, fk(self.asset_ir(slot_asset_key(entity, choice.name))), poses)
        return poses

    def close(self) -> None:
        if self._pair_reader is not None:
            self._pair_reader.flush_overflow()
        self._compiled = False
        self._native_objects = {}
        if self.render_pipeline is not None:
            self.render_pipeline._close()

    # ------------------------------------------------------------ backend hooks
    def seed_rng(self, seeds: int | np.ndarray, mask: Any = None) -> None:
        """Seed native randomness before build or an explicitly seeded reset/reload.

        With ``seeding="global"`` this receives one Python int and no mask at
        build; ordinary or masked resets never touch the global RNG. With ``"per_env"``
        it receives packed uint64 seeds in mask order in one call. Backends may
        stage seeds here if their native simulator does not yet exist.
        """

    @abstractmethod
    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: FrozenSet[Role]) -> None:
        """Add every entity of ``scene`` (with the build-time values in ``sample``). Both asset sets are
        always given; they are lazy, so load only what the roles you play need. Don't compile yet."""

    def prepare(self, mask: Any = None) -> None:
        """Reload stage 2: build what can exist before compiling (e.g. Isaac: spawn and clone)."""

    @abstractmethod
    def compile(self) -> None:
        """Compile / start the simulation; afterwards ``state_space`` and ``index`` are final."""

    def reset_envs(self, mask: Any = None) -> None:
        """Clear transient solver state (warm starts, contact caches) of the selected envs."""

    def _validate_reset_sample(self, sample: SceneSample) -> None:
        """Check already-host sampled data before merging it or mutating the engine."""

    def apply_reset_sample(self, sample: SceneSample, mask: Any = None) -> None:
        """Apply reset-time non-state overrides (mass, scale, actuator gains, deformable pose, etc.).

        Canonical rigid poses/joints/targets are restored separately by write_state.
        """

    def bind_deformable_attachments(self, mask: Any = None) -> None:
        """Bind the initial vertex offsets after the core writes selected initial state.

        Backends with fixed native bindings may do this at build instead if they
        reject scene poses that cannot be represented by those bindings.
        """

    def park_slot_choice(self, slot: str, choice: int, pose: Any, mask: Any) -> None:
        """Move, freeze and hide an inactive choice for the selected rows in park mode.

        Park builds create every variant. A slot write must unhide the chosen
        variant and park every inactive one on the selected rows, including
        on the first reset. The core does not issue a second parking pass.
        """
        raise NotImplementedError("This backend has not implemented park-mode slots")

    def reload_envs(self, sample: SceneSample, mask: Any) -> None:
        """Rebuild only the selected envs. Only called with the ``masked_reload`` capability."""
        raise NotImplementedError

    @abstractmethod
    def step(self) -> float:
        """Advance every environment by ``world_timestep``; returns the elapsed time."""

    # ------------------------------------------------------------ state and actuation
    def overlay_controller_space(self, space: DictSpace) -> DictSpace:
        """Backend helper: overlay registered controller L1 spaces on the native state space."""
        return self._controller_state.space(space)

    def overlay_controller_state(self, state: StateDict, mask: Any = None, *, rows=None) -> StateDict:
        """Backend helper: overlay controller L1 state (outside the backend's native state cache)."""
        return self._controller_state.state(state, mask, rows=rows)

    def check_reload_choice(self, name, choice):
        """Reload topology is batch-wide. Validate host echoes without reading back device state."""
        from ..state.arrays import host_array, to_numpy

        values = to_numpy(choice) if self.debug else host_array(choice)
        if values is not None and np.any(values != self._scene_values[name]["choice"][0]):
            raise SelectionError(f"Slot {name!r} has fixed topology; reload the scene with the new choice")

    def complete_slot_writes(self, fields, patches, rows, mask):
        """Complete checked, backend-owned patches before any state mutation.

        Shared slots are single entities, not a collection of independent poses.
        One packed read suffices for all partial switches; full resets and
        snapshot restores never read state. Split choices keep their own fields.
        """
        current = None
        for name, slot in self.slot_specs.items():
            patch = patches.get(name)
            if not patch or f.SLOT_CHOICE not in patch:
                continue
            if self.slot_modes[name] == "reload":
                self.check_reload_choice(name, fields[name][f.SLOT_CHOICE])
                continue
            if name in self.split_slots:
                continue
            space = self.state_space[name]
            missing = set(space.keys()).difference(patch, f.OPTIONAL_FIELDS)
            if not missing:
                continue
            if current is None:
                current = self.state(mask=mask)
            prior = current[name]
            chosen = patch[f.SLOT_CHOICE]
            for key in missing:
                patch[key] = prior[key]
            if slot.allow_empty:
                # Select defaults on the device; no host inspection of choice or mask.
                empty = prior[f.SLOT_CHOICE] == -1
                for i, obj in enumerate(slot.choices):
                    defaults = sampled_slot_fields(self, slot, obj, space)
                    selected = (empty & (chosen == i))[:, None]
                    for key in missing:
                        value = self.backend.asarray(defaults[key], dtype=space[key].dtype, device=self.device)
                        patch[key] = self.backend.where(selected, value[rows], patch[key])
            if f.ROOT_TWIST in missing:
                for i, obj in enumerate(slot.choices):
                    if obj.fixed:
                        fixed = (chosen == i) | (prior[f.SLOT_CHOICE] == i)
                        patch[f.ROOT_TWIST] = self.backend.where(fixed[:, None], 0., patch[f.ROOT_TWIST])

    def stage_controller_write(self, fields: StateDict, mask: Any = None, *, rows=None):
        """Backend helper: split off validated controller writes, returning (native_fields, commit).

        Call ``commit()`` only after successfully writing the native fields. These three helpers
        let backends expose generic controller replay state without allocating controller buffers.
        """
        if not self.capabilities.coupling_active:
            fields = self._implicit_couplings(fields, mask, rows)
        native, updates = self._controller_state.stage(fields, mask, rows=rows)
        return native, lambda: self._controller_state.commit(updates)

    def _implicit_couplings(self, fields, mask, rows):
        """A backend without switches can only represent all-engaged packets."""
        from ..state.arrays import to_numpy

        result = fields
        for entity, values in fields.items():
            if entity == f.NATIVE or f.COUPLING_ACTIVE not in values:
                continue
            flags = to_numpy(values[f.COUPLING_ACTIVE])
            if rows is None:
                rows = self._row_ids(mask)
            if flags.dtype != np.bool_ or flags.ndim != 2 or len(flags) != len(rows):
                raise ValueError(f"Expected a packed boolean matrix for {entity}.{f.COUPLING_ACTIVE}")
            if not flags.all():
                raise unsupported(WORLD_RULES, "world.coupling_active", f"{entity}/{f.COUPLING_ACTIVE}",
                                  f"{self.backend_name}: cannot restore a disabled joint coupling on {entity!r}",
                                  consumer=self.backend_name, role="physics")
            if result is fields:
                result = dict(fields)
            result[entity] = {k: v for k, v in values.items() if k != f.COUPLING_ACTIVE}
            if not result[entity]:
                del result[entity]
        return result

    def _require_native_state(self, detail=None, *, implemented=True):
        from ..errors import unsupported
        from .build_report import WORLD_RULES

        if detail is None:
            if "physics" not in self.roles:
                detail = "this world has no physics role"
            elif self.hosted_physics:
                detail = "hosted physics does not transfer native state"
            elif not self._compiled:
                detail = "compile the world before requesting native state"
            elif not self.capabilities.native_checkpoint:
                detail = "no native state contract is declared"
            elif not implemented:
                detail = "native state is not implemented"
            else:
                return
        raise unsupported(WORLD_RULES, "world.native.state", "physics/native_state",
                          f"{self.backend_name}: {detail}", consumer=self.backend_name, role="physics")

    @property
    def native_state_space(self) -> DictSpace:
        """Device-native checkpoint schema; whole-batch codecs expose one indivisible record."""
        self._require_native_state(implemented=False)

    def native_state(self, mask: Any = None) -> StateDict:
        """Checkpoint packed rows (or the complete batch) without extracting portable state."""
        self._require_native_state(implemented=False)

    def write_native_state(self, native: StateDict, mask: Any = None) -> None:
        """Restore native state without applying the portable setters."""
        self._require_native_state(implemented=False)

    def native_controller_arrays(self, mask=None, *, rows=None):
        """Core-owned leaves for backends building a native checkpoint."""
        values = self._controller_state.values
        if (mask is None and rows is None) or not values:
            return values
        if rows is None:
            rows = self._row_ids(mask)
        rows = self.backend.asarray(rows, dtype=self.backend.default_index_dtype, device=self.device)
        return {entity: {key: value[rows] for key, value in leaves.items()} for entity, leaves in values.items()}

    def stage_native_controller_write(self, values, mask=None, *, rows=None):
        """Restore checked controller leaves after the native backend commits."""
        from ..state.fields import CONTROLLER

        _, updates = self._controller_state.stage({entity: {CONTROLLER: fields} for entity, fields in values.items()},
                                                  mask, rows=rows)
        return lambda: self._controller_state.commit(updates)

    @property
    @abstractmethod
    def state_space(self) -> DictSpace:
        """Describes ``state()`` (entity -> field -> array), with names, units, frames in metadata."""

    @abstractmethod
    def state(self, mask: Any = None) -> StateDict:
        """L0 + L1 state, batched, cached until the next step or write. With ``mask``, only the
        selected envs' rows, in env order. The returned mappings can be edited independently
        of the world's cache. Array leaves can be shared; treat them as read-only."""

    @abstractmethod
    def write_state(self, fields: StateDict, mask: Any = None) -> None:
        """Write a subtree for selected envs (packed rows). A slot choice activates that variant
        before applying the rest of the slot state. Shared slots retain omitted fields
        (sampled defaults if empty); split choices retain their own state. A reload
        slot cannot change choice here. Derived body poses may be recomputed."""

    def bind_actuator_actions(self, entity, kind, names):
        """Admit exact named transmissions on the compiled world; no policy approximation by default."""
        from .actuator_binding import refuse_actuator

        refuse_actuator(self, entity, names[0] if names else '',
                        f'{self.backend_name}: no compiled named actuator action implementation')

    def set_named_actuator_targets(self, entity, kind, names, values, mask=None):
        """Write validated compiled targets by exact actuator name and kind."""
        from .actuator_binding import refuse_actuator

        refuse_actuator(self, entity, names[0] if names else '',
                        f'{self.backend_name}: compiled named actuator targets are unsupported')

    @abstractmethod
    def set_actuator_targets(self, entity: str, kind: ActuatorTargetKind, values: Any,
                          actuator_ids: Optional[Sequence[int]] = None, mask: Any = None) -> None:
        """Set targets by canonical actuator IDs (``None``: all actuators of ``kind``)."""

    @property
    @abstractmethod
    def index(self) -> IndexMaps:
        """Canonical <-> native joint / body index maps per entity."""

    def _coupling_column(self, entity, follower):
        names = [c.follower for c in self.asset_ir(entity).couplings]
        if names.count(follower) != 1:
            raise ValueError(f"Expected one coupling with follower {entity}.{follower}")
        return names.index(follower)

    def _unsupported_coupling(self):
        return unsupported(WORLD_RULES, "world.coupling_active", "physics/coupling_active",
                           f"{self.backend_name}: runtime joint coupling requires local MuJoCo or MJWarp",
                           consumer=self.backend_name, role="physics")

    def coupling_active(self, entity: str, follower: str, *, mask=None):
        """Read an owned boolean vector, one entry per selected row in canonical order."""
        raise self._unsupported_coupling()

    def set_coupling_active(self, entity: str, follower: str, active, *, mask=None) -> None:
        """Set one IR joint coupling for the next solve (bool vector of selected rows)."""
        raise self._unsupported_coupling()

    _pair_reader: PairReader | None = None

    def _require_contact_pairs(self) -> PairReader:
        if self._pair_reader is None:
            raise RuntimeError('Build with SceneSpec.contact_pairs=ContactPairsSpec() to read contact pairs')
        return self._pair_reader

    @property
    def contact_pair_names(self) -> tuple[tuple[str, str, str], ...]:
        """Canonical (entity, link, collision geom) names; a scene flex uses (entity, "surface", "surface")."""
        return self._require_contact_pairs().names

    def contact_pairs(self, *, clear_union: bool = True,
                      refresh: Literal["collision"] | None = None) -> ContactPairsReading:
        """Return the last solved substep (before integration) and optional since-clear union.

        ``refresh="collision"`` instead computes active contacts (``efc_address >= 0``)
        at the current state, including immediately after a reset or state write.
        This extra collision pass can be much slower than reading the last solve.
        The snapshot has ``solved=False`` and NaN forces. This does not advance
        time, replace the solved snapshot or change the union (clear_union ignored).
        """
        reader = self._require_contact_pairs()
        if refresh == "collision":
            return reader.collision(self)
        if refresh is not None:
            raise ValueError('contact_pairs.refresh must be "collision" or None')
        return reader.read(clear_union)

    def native_model(self, env_id: int) -> object | None:
        """Compiled native model for a local row. Override for row-specific handles."""
        return self.native

    def mujoco_sidecar(self):
        """Local CPU MuJoCo queries for a compiled Newton or MJWarp world."""
        raise unsupported(WORLD_RULES, "world.mujoco_sidecar", "physics/mujoco_sidecar",
                          f"{self.backend_name}: requires a compiled local Newton rigid world or standalone MJWarp world",
                          consumer=self.backend_name, role="physics")

    def native_binding(self, entity: str, env_id: int = 0) -> NativeBinding:
        """Return the compiled local model and canonical index for an entity.

        An invalid ``env_id`` raises ValueError. Hosted, uncompiled and unknown
        entity bindings raise UnsupportedError and do not expose native handles.
        """
        row = _native_binding_row(env_id, self.batch_size)
        if self._compiled and not self.hosted_physics:
            binding = self.index.get(entity)
            if binding is not None:
                model = self.native_model(row)
                if model is not None:
                    return NativeBinding(model, binding)
        raise _native_binding_unavailable(self.backend_name, entity)

    @property
    @abstractmethod
    def native(self) -> Any:
        """The backend's own handle (mjModel / mjData, gs.Scene, Isaac stage, ...), for native nodes."""
