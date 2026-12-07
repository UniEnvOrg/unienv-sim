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
from abc import ABC, abstractmethod
from contextlib import nullcontext
from typing import Any, FrozenSet, Literal, Mapping, Optional, Sequence

import numpy as np
from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.utils.control_util import is_integer_multiple
from unienv_interface.world import World

from ..assets.asset import Assets
from ..errors import unsupported
from ..scene.parity import FallbackItem
from ..scene.sample import SceneSample, SceneSampler, _mask_ids
from ..scene.spec import ClothGrid, ParticleBlock, Rod, SceneSpec, VolumeGrid
from ..state import fields as f
from ..state.fields import StateDict
from ..state.kinematics import body_poses_from_joints, compose_pose
from ..state.layout import (
    joint_reference_position,
    joint_slices,
    slot_asset_key,
    slot_entity,
)
from ..viz.api import Viz
from ._build_report import (
    DEFORMABLE_RULES,
    OVERRIDE_RULES,
    WORLD_RULES,
    BuildReport,
    deformable_adapter_decisions,
    sensor_decision,
    slot_decision,
)
from ._controller_state import ControllerState
from ._native_elements import apply_native, bind_native
from ._plans import PhysicsPlan, RenderInputs, Role
from .capabilities import PhysicsCapabilities, resolve_slot_modes
from .index import IndexMaps

ActuatorTargetKind = Literal["position", "velocity", "effort"]


_LOG = logging.getLogger("unienv_sim.build")
_LOCAL_CONTROL_INTERVAL = nullcontext()  # Stateless; returning it per tick does not allocate.


class SimWorld(World, RenderInputs, ABC):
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
    viz: Viz

    def __init__(self, scene: SceneSpec, *, num_envs: int, device: Any = None,
                 seed: Optional[int] = None, options: Optional[Mapping[str, Any]] = None):
        """``options`` are this backend's section of ``scene.physics.backends`` merged with make_world's
        ``options``; unknown keys must raise."""
        self.scene = scene
        if not hasattr(self, "backend_name"):
            self.backend_name = type(self).__name__
        self.sampler = SceneSampler(scene, num_envs, seed)
        self.batch_size = num_envs
        self.device = device
        self.options = dict(options or {})
        # Plugins may choose a different backend or an integral physics substep.
        self.backend = NumpyComputeBackend
        self.world_timestep = scene.control_dt
        self.roles = frozenset({"physics"})
        self.viz = Viz(num_envs, camera_debug=any("rgb_debug" in cam.outputs for cam in scene.cameras))
        self._init_render_plan()
        caps = getattr(self, "capabilities", PhysicsCapabilities())
        self._slots_by_name = {s.name: s for s in scene.slots}
        self._set_physics_plan(PhysicsPlan(self.backend_name, self.roles, caps,
                                           resolve_slot_modes(scene, caps, type(self).__name__)))
        self._upstream_versions = {}
        self._built_asset_irs = {}
        self._built_asset_scales = {}
        self._scene_values = {}
        self._native_objects, self._sensor_choices = {}, {}
        self._compiled = False
        self._pending = None
        self._controller_state = ControllerState(self)
        self._parity = BuildReport()

    @property
    def physics_plan(self) -> PhysicsPlan:
        return self._physics_plan

    def adopt(self, plan: PhysicsPlan, *, check_timestep: bool = False) -> None:
        """Accept the resolved physics inputs without building native resources."""
        self.roles, self.backend_name = plan.roles, plan.backend_name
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
        self._set_native(plan.native)
        self.sampler.configure(slot_modes=plan.slot_modes, asset_overrides=plan.asset_overrides)
        self._configure_slot_layouts(plan.split_slots)

    @property
    def slot_modes(self):
        return self.physics_plan.slot_modes

    @property
    def _override_plans(self):
        return self.physics_plan.override_bindings

    @property
    def _recorded_option_overrides(self):
        return self.physics_plan.recorded_options

    @property
    def _physics_option_sections(self):
        return self.physics_plan.physics_sections

    @property
    def _render_option_sections(self):
        return self.physics_plan.render_sections

    def _adopt_ledger(self, ledger):
        self._parity = ledger
        self._plan_deformables()

    def _adopt_client_inputs(self, viz, sensor_choices):
        viz._camera_debug = self.viz._camera_debug
        viz._enabled |= viz._camera_debug
        self.viz = viz
        self._sensor_choices = sensor_choices

    def _begin_host_build(self):
        self._parity.begin()
        self._native_objects = {}
        self._compiled = False

    def _ids(self, mask):
        if mask is not None and self.backend.is_backendarray(mask):
            mask = self.backend.to_numpy(mask)
        return _mask_ids(mask, self.batch_size)

    def _sample(self, phase, seed, ids, *, previous=None):
        if seed is not None and len(ids):
            self.sampler._reseed(seed, ids)
        mask = np.zeros(self.batch_size, dtype=bool)
        mask[ids] = True
        sample = self.sampler.sample(phase, mask)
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
    def asset_report(self):
        """Ranked source provenance by consumer, then entity (including slot choices)."""
        physics = {name: handle.provenance for name, handle in self.physics_assets.items()
                   if getattr(handle, "provenance", None) is not None}
        report = {f"{self.backend_name}:physics": physics} if physics else {}
        if self.render_pipeline is not None:
            report.update({key: items for key, items in self.render_pipeline.asset_report().items() if items})
            materials = {key: items for key, items in self.render_pipeline.material_report().items() if items}
            if materials:
                report["materials"] = materials
        return report

    def control_interval(self, ticks, dt, *, defer_targets=False, return_state=False):
        """Scope consecutive physics ticks; local worlds require no staging."""
        return _LOCAL_CONTROL_INTERVAL

    def reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Full reload samples all fields and calls build; masked reload calls reload_envs."""
        if self.viz.enabled:
            self.viz.end_frame()
        full = mask is None or not self._compiled
        ids = self._ids(mask)
        if full:
            self._parity.begin()
            self._deformable_build_rows = None
            self._compiled = False
            self._native_objects = {}
            for row in self._native_report.values():
                if row["status"] == "built":
                    row["status"] = "pending"
            previous, self._scene_values = self._scene_values, {}
            self._controller_state = ControllerState(self)
            # UniEnv can mask observations on the first reset; the first build still needs all envs.
            sample = self._sample("build", seed, self._ids(None), previous=previous)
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
            self._write_initial_state(sample.env_ids, effective_mask)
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
        items = self._record_build_decisions(full=full)
        self._parity.status = "built"
        return items

    def reset(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Reset selected envs from the retained initial scene and freshly sampled reset fields."""
        if not self._compiled:
            raise RuntimeError("Build the world through reload() before calling reset() directly")
        if self.viz.enabled:
            self.viz.end_frame()
        ids = self._ids(mask)
        if len(ids):
            sample = self._sample("reset", seed, ids)
            self._seed_simulator(ids, mask=mask, explicit_seed=seed is not None)
            self.reset_envs(mask=mask)
            self.apply_reset_sample(sample, mask=mask)
            self._write_initial_state(ids, mask)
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
                if name in getattr(renderer, "_native_report", {}):
                    return renderer.native_element(name)
        if name in self._native_report:
            raise KeyError(f"Native element {name!r} was ignored for backend {self.backend_name!r}")
        raise KeyError(f"No native element {name!r}")

    def recorded_scene(self, *, build_report=None):
        """Snapshot of the authored scene plus native settings observed at build."""
        from dataclasses import replace

        scene = self.scene.snapshot() if hasattr(self.scene, "snapshot") else self.scene
        report = self.build_report() if build_report is None else build_report
        physics = scene.physics
        if options := getattr(self, "_recorded_option_overrides", None):
            # A driven replay has no original make_world(options=...) call.
            # Record only the explicit overrides, not the observed defaults.
            key = f"{self.backend_name}:physics"
            section = dict(physics.backends.get(key, {}))
            for group, value in options.items():
                base = section.get(group, {})
                section[group] = ({**base, **value} if isinstance(base, Mapping) and isinstance(value, Mapping) else value)
            physics = replace(physics, backends={**physics.backends, key: section})
        return replace(scene, physics=physics, metadata={**scene.metadata, "native_options": report["native_options"]})

    def _plan_deformables(self):
        """Compute static rest and calibration evidence once per frozen scene."""
        if hasattr(self, "_deformable_plan_rows"):
            return
        rows = self._deformable_plan_rows = {}
        consumer = f"{self.backend_name}:physics"
        for spec in self.scene.deformables:
            row = rows[spec.name] = {"representation": spec.representation}
            subject = f"deformable/{spec.name}"
            args = dict(subject=spec.name, consumer=consumer, role="physics")
            if isinstance(spec.asset, (Rod, ClothGrid, VolumeGrid, ParticleBlock)):
                self._parity.plan_deformable(DEFORMABLE_RULES.decide("deformable.rest.procedural", subject, **args))
            for item in deformable_adapter_decisions(self.backend_name, spec.representation, subject, **args):
                self._parity.plan_deformable(item)
            if result := spec.material.calibration.get(self.backend_name):
                row["calibration"] = result
                detail = f"{result.get('reference')} reference; relative RMSE: {result.get('relative_rmse')}"
                if held_out := result.get("validation_channel_relative_rmse"):
                    detail += f"; held-out per-channel relative RMSE: {held_out}"
                self._parity.plan_deformable(DEFORMABLE_RULES.decide(
                    "deformable.calibration", subject, **args, accepted=("deformable.calibration",), detail=detail))

    def _deformable_report(self):
        """Planned view for adapters that still contribute build evidence through this hook."""
        self._plan_deformables()
        return {name: {**row, "fallbacks": [item.to_metadata() for item in self._parity.deformable_plan(f"deformable/{name}")]}
                for name, row in self._deformable_plan_rows.items()}

    def _physics_build_evidence(self, full):
        items = ()
        if full:
            self._plan_deformables()
            if type(self)._deformable_report is SimWorld._deformable_report:
                self._deformable_build_rows = self._deformable_plan_rows
                items = self._parity.deformable_plan()
            else:
                # Consume legacy adapter contributions once, not on every report read.
                rows = self._deformable_report()
                items = tuple(FallbackItem(**item) for row in rows.values() for item in row.pop("fallbacks"))
                self._deformable_build_rows = rows
        return (*items, *self._physics_adapter_decisions())

    def _record_asset_decisions(self):
        if self.render_pipeline is not None:
            self.render_pipeline._record_asset_decisions()
        for entity, handle in self.physics_assets.items():
            for report in getattr(handle, "selections", {}).values():
                for item in report.selection.fallbacks:
                    self._parity.add(item, scope=f"entity/{entity}")

    def _physics_adapter_decisions(self):
        return ()

    def _record_build_decisions(self, *, full=True):
        consumer = f"{self.backend_name}:physics"
        self._record_asset_decisions()
        for name, sensor in self._sensor_choices.items():
            self._parity.add(sensor_decision(name, sensor["kind"], sensor["computed"], consumer),
                             outputs=(f"sensor/{name}",))
        for name, mode in self.slot_modes.items():
            self._parity.add(slot_decision(self.backend_name, name, mode))
        for entity, bindings in self._override_plans.items():
            for binding in bindings:
                target = f"{binding.scope}/{binding.target}/{binding.field}"
                self._parity.add(OVERRIDE_RULES.decide("override.native", f"entity/{entity}/override/{target}",
                                                      subject=entity, detail=target, consumer=consumer, role="physics"))
        items = self._physics_build_evidence(full)
        sensor_outputs = {f"sensor/{name}" for name in self._sensor_choices}
        for item in items:
            outputs = (item.subject_id,) if item.subject_id in sensor_outputs else ()
            self._parity.add(item, outputs=outputs)
        if self.render_pipeline is not None:
            self.render_pipeline._record_output_decisions()
        return items

    def build_report(self):
        """Versioned applied decisions and provenance for the most recent build attempt."""
        from ..plugins.upstream import version_warnings
        from .native_options import build_evidence

        if self._parity.status == "failed":
            self._record_asset_decisions()
        pipeline = self.render_pipeline
        # The failed operation can have lost its host or left native readback
        # unavailable. In either case, preserve the original failure.
        if self._parity.status == "failed":
            options = {"unavailable": "build did not complete"}
        else:
            try:
                options = build_evidence(self)
            except (ConnectionError, TimeoutError, OSError) as error:
                options = {"unavailable": str(error)}
        assets = self.asset_report()
        materials = assets.pop("materials", {})
        self._plan_deformables()
        ledger = self._parity
        planned = ledger.status in {"frozen", "building"}
        deformables = {}
        for name, row in (getattr(self, "_deformable_build_rows", None) or self._deformable_plan_rows).items():
            subject = f"deformable/{name}"
            fallbacks = ([item.to_metadata() for item in ledger.deformable_plan(subject)] if planned
                         else ledger.records(role="physics", subject_id=subject, fallbacks_only=True))
            deformables[name] = {**row, "fallbacks": fallbacks}
        return self._parity.snapshot(
            native_elements=self._native_report, sensors=self._sensor_choices, native_options=options,
            native_nodes=getattr(self, "_native_node_report", {}), host_nodes=getattr(self, "_host_node_report", {}),
            upstream_versions=self._upstream_versions, warnings=version_warnings(self._upstream_versions),
            deformables=deformables,
            slots={name: {"mode": mode, "fallbacks": ledger.records(
                       role="physics", subject_id=f"slot/{name}", fallbacks_only=True)}
                   for name, mode in self.slot_modes.items()},
            render_fallbacks=pipeline.render_fallback_report() if pipeline is not None else {},
            lighting={consumer: {k: v for k, v in selected.to_metadata().items() if k != "fallbacks"}
                      for consumer, selected in pipeline.lighting_report().items()}
            if pipeline is not None else {},
            assets={consumer: {entity: selection.to_metadata() for entity, selection in rows.items()}
                    for consumer, rows in assets.items()}, materials=materials,
            backdrop=pipeline.backdrop_report() if pipeline is not None else {},
        )

    def sampled_scene(self, mask: Any = None) -> SceneSample:
        """A concrete snapshot of the current scene, including values retained from earlier phases.

        This is useful to reload_envs implementations that rebuild from scratch even
        when some fields were not redrawn. Returned NumPy arrays are in env order.
        """
        ids = self._ids(mask)

        def pack(tree):
            return {key: pack(value) if isinstance(value, Mapping) else value[ids]
                    for key, value in tree.items()}

        return SceneSample("build", ids, pack(self._scene_values))

    def record_state(self, mask=None, *, level="L1", include_render=None):
        """Pack transferable physics state and, when controlled, runtime rendering values.

        Set ``include_render=True`` up front for a recording whose cameras or
        lights will be edited after the first frame. The backend's physics
        state schema is unchanged; this envelope is for recording and replay.
        """
        from ..state.compat import select

        out = {"physics": select(self.state(mask=mask), level)}
        render = self._record_render_state(mask, include_render)
        if render is not None:
            out["render"] = render
        return out

    def _record_render_state(self, mask, include_render):
        pipe = self.render_pipeline
        if pipe is None or not (pipe.has_runtime_render_state if include_render is None else include_render):
            return None

        def convert(tree):
            return {k: convert(v) if isinstance(v, Mapping) else
                    self.backend.asarray(v, dtype=self.backend.float64, device=self.device)
                    for k, v in tree.items() if not isinstance(v, Mapping) or v}

        return convert(pipe.render_state(mask))

    def record_state_space(self, *, level="L1", include_render=None):
        """Batched schema suitable for a UniEnv replay buffer (unbatch when recording one env)."""
        from ..state.compat import select

        xp, device = self.backend, self.device

        def spaces(tree):
            return DictSpace(xp, {k: spaces(v) if isinstance(v, Mapping) else BoxSpace(
                xp, low=-np.inf, high=np.inf, shape=v.shape, dtype=v.dtype, device=device)
                for k, v in tree.items()}, device=device)

        # A backend's schema defines the canonical fields. No native read or
        # full-batch transfer is necessary just to allocate recording storage.
        source = self.state_space
        selected = select({entity: fields.spaces for entity, fields in source.spaces.items()}, level)
        out = {"physics": DictSpace(xp, {entity: DictSpace(xp, fields, device=device)
                                        for entity, fields in selected.items()}, device=device)}
        render = self._record_render_state(None, include_render)
        if render is not None:
            out["render"] = spaces(render)
        return DictSpace(xp, out, device=device)

    def write_record_state(self, snapshot, mask=None):
        """Restore a recorded physics/render packet for state replay."""
        if "render" in snapshot:
            if self.render_pipeline is None:
                raise ValueError("Recording carries render state but this world has no render pipeline")
            self.render_pipeline.validate_render_state(snapshot["render"], mask=mask)
        self.write_state(snapshot["physics"], mask=mask)
        if "render" in snapshot:
            self.render_pipeline.write_render_state(snapshot["render"], mask=mask)

    def sampled_overrides(self, sample: SceneSample, asset_key: str):
        """Yield canonical bindings and packed draws for a built asset, including slot choices."""
        if not self._override_plans.get(asset_key):
            return
        values = sample.values.get(asset_key, {})
        if "/" in asset_key and not values:
            slot, choice = asset_key.split("/", 1)
            values = sample.values.get(slot, {}).get("choices", {}).get(choice, {})
        if "overrides" in values:
            for binding in self._override_plans[asset_key]:
                yield binding, binding.value(values["overrides"])

    def _configure_slot_layouts(self, split):
        self.split_slots = split
        self._variant_assets = {slot_entity(s.name, obj.name): slot_asset_key(s.name, obj.name)
                                for s in self.scene.slots if s.name in split for obj in s.choices}

    def _initial_state_array(self, value, space):
        return self.backend.asarray(value, dtype=space.dtype, device=self.device)

    def _write_initial_state(self, ids, mask):
        fields = {}
        n = len(ids)

        def joint_defaults(key, ir, selected_ids, values):
            linear = {joint.name for joint in ir.movable_joints if joint.type == "prismatic"}
            scale = self._built_asset_scales.get(key, 1.)
            overrides = {binding.target: binding.value(values["overrides"]) * (scale if binding.target in linear else 1.)
                         for binding in self._override_plans.get(key, ()) if binding.field == "default_position"}
            overrides.update(values.get("initial_joint_positions", {}))
            slices = joint_slices(ir)
            unknown = overrides.keys() - slices.keys()
            if unknown:
                raise ValueError(f"Unknown initial joints on {ir.name!r}: {sorted(unknown)}")
            coords = []
            for j in ir.movable_joints:
                _, width, _, _ = slices[j.name]
                m = len(selected_ids)
                if j.name in overrides:
                    q = np.asarray(overrides[j.name][selected_ids], dtype=float)
                    if width == 1 and q.shape == (m,):
                        q = q[:, None]
                    if q.shape != (m, width):
                        raise ValueError(f"Initial {j.name!r} must supply {width} coordinates per row")
                else:
                    q = np.broadcast_to(joint_reference_position(j), (m, width))
                if j.type in ("spherical", "floating"):
                    q = q.copy()
                    norm = np.linalg.norm(q[:, -4:], axis=1, keepdims=True)
                    if not np.all(np.isfinite(norm) & (norm > 0)):
                        raise ValueError(f"Initial {j.name!r} quaternion must be finite and nonzero")
                    q[:, -4:] /= norm
                coords.append(q)
            return np.concatenate(coords, axis=1) if coords else np.empty((len(selected_ids), 0))

        def initial(entity, pose, ir=None, q=None, choices=None, active=None):
            space = self.state_space[entity]
            data = {f.ROOT_POSE: pose, f.ROOT_TWIST: np.zeros((n, 6))}
            if choices is not None:
                data[f.SLOT_CHOICE] = choices
            if active is not None:
                data[f.ACTIVE] = active
            if ir is not None and q is not None:
                if f.JOINT_POS in space.keys():
                    data[f.JOINT_POS] = q
                    data[f.JOINT_VEL] = np.zeros((n, space[f.JOINT_VEL].shape[1]))
                if ir.actuators:
                    targets = np.zeros((n, len(ir.actuators)))
                    slices = joint_slices(ir)
                    for i, actuator in enumerate(ir.actuators):
                        start, width, _, _ = slices[actuator.joint]
                        if actuator.kind == "position" and width == 1:
                            targets[:, i] = q[:, start]
                    data.update({f.ACTUATOR_TARGET_POS: targets, f.ACTUATOR_TARGET_VEL: np.zeros_like(targets),
                                 f.ACTUATOR_EFFORT: np.zeros_like(targets)})
            fields[entity] = {key: self._initial_state_array(value, space[key])
                              for key, value in data.items() if key in space.keys()}

        for entity in (*self.scene.robots, *self.scene.objects):
            values = self._scene_values[entity.name]
            pose = values["base_pose" if "base_pose" in values else "pose"][ids]
            ir = self.asset_ir(entity.name)
            initial(entity.name, pose, ir, joint_defaults(entity.name, ir, ids, values))

        for slot in self.scene.slots:
            values = self._scene_values[slot.name]
            indices = values["choice"][ids]
            split = slot.name in self.split_slots
            representative = None if split else self.asset_ir(slot.name)
            local = np.empty((n, 7))
            q = None if split else np.empty((n, sum(v[1] for v in joint_slices(representative).values())))
            for i, obj in enumerate(slot.choices):
                selected = indices == i
                local_pose = values["choices"][obj.name]["pose"][ids]
                local[selected] = local_pose[selected]
                key = slot_asset_key(slot.name, obj.name)
                variant = self.asset_ir(key)
                choice_values = values["choices"][obj.name]
                if split:
                    initial(slot_entity(slot.name, obj.name), compose_pose(values["pose"][ids], local_pose),
                            variant, joint_defaults(key, variant, ids, choice_values), active=selected)
                else:
                    q[selected] = joint_defaults(key, variant, ids[selected], choice_values)
            initial(slot.name, compose_pose(values["pose"][ids], local), representative, q, choices=indices)
        for spec in self.scene.deformables:
            from ..assets.deformables import initial_deformable_state

            fields[spec.name] = initial_deformable_state(spec, self.rest_geometry(spec.name),
                                                         self._scene_values[spec.name]["pose"][ids])
        if fields:
            self.write_state(fields, mask=mask)
        if any(spec.attachments for spec in self.scene.deformables):
            self.bind_deformable_attachments(mask=mask)

        for slot in self.scene.slots:
            if self.slot_modes[slot.name] != "park":
                continue
            indices = self._scene_values[slot.name]["choice"][ids]
            for choice in range(len(slot.choices)):
                inactive = ids[indices != choice]
                if len(inactive):
                    selection = np.zeros(self.batch_size, dtype=bool)
                    selection[inactive] = True
                    self.park_slot_choice(slot.name, choice, self._park_pose(slot.name, choice, len(inactive)),
                                          self.backend.asarray(selection, device=self.device))

    def _park_pose(self, slot, choice, nrows):
        # Keep choices apart even when collision filtering cannot vary per environment.
        slot_index = tuple(self.slot_modes).index(slot)
        pose = (1e6 * (choice + 1), 1e6 * (slot_index + 1), -1e6, 1, 0, 0, 0)
        return self.backend.asarray(np.broadcast_to(pose, (nrows, 7)), device=self.device,
                                    dtype=self.state_space[slot][f.ROOT_POSE].dtype)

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

        A write of slot ``choice`` activates/unhides the named variant; builds in park
        mode must create all variants. The canonical state exposes only the active one.
        """
        raise NotImplementedError("This backend has not implemented park-mode slots")

    def reload_envs(self, sample: SceneSample, mask: Any) -> None:
        """Rebuild only the selected envs. Only called with the ``masked_reload`` capability."""
        raise NotImplementedError

    @abstractmethod
    def step(self) -> float:
        """Advance every environment by ``world_timestep``; returns the elapsed time."""

    # ------------------------------------------------------------ state and actuation
    def _with_controller_space(self, space: DictSpace) -> DictSpace:
        """Backend helper: overlay registered controller L1 spaces on the native state space."""
        return self._controller_state.space(space)

    def _with_controller_state(self, state: StateDict, mask: Any = None) -> StateDict:
        """Backend helper: overlay controller L1 state (outside the backend's native state cache)."""
        return self._controller_state.state(state, mask)

    def _stage_controller_write(self, fields: StateDict, mask: Any = None):
        """Backend helper: split off validated controller writes, returning (native_fields, commit).

        Call ``commit()`` only after successfully writing the native fields. These three helpers
        let backends expose generic controller replay state without allocating controller buffers.
        """
        native, updates = self._controller_state.stage(fields, mask)
        return native, lambda: self._controller_state.commit(updates)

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
        before applying the rest of the slot state. Derived body poses may be recomputed."""

    @abstractmethod
    def set_actuator_targets(self, entity: str, kind: ActuatorTargetKind, values: Any,
                          actuator_ids: Optional[Sequence[int]] = None, mask: Any = None) -> None:
        """Set targets by canonical actuator IDs (``None``: all actuators of ``kind``)."""

    @property
    @abstractmethod
    def index(self) -> IndexMaps:
        """Canonical <-> native joint / body index maps per entity."""

    @property
    @abstractmethod
    def native(self) -> Any:
        """The backend's own handle (mjModel / mjData, gs.Scene, Isaac stage, ...), for native nodes."""
