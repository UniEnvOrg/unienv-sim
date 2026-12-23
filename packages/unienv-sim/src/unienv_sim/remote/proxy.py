"""Client adapters for the simulator roles; the composer retains scene and task state."""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, fields, replace
from math import prod

import numpy as np

from ..errors import SelectionError, UnsupportedError
from ..scene.parity import FallbackItem
from ..scene.sample import mask_ids
from ..state import fields as f
from ..state.arrays import to_numpy
from ..viz.api import DebugPrimitive
from ..world.plans import NativePlan, _renderer_native_report
from ..world.index import EntityIndex
from ..world.renderer import Renderer
from ..world.sim_world import SimWorld
from .documents import (
    archive_assets,
    pack_lighting,
    pack_sample,
    pack_segmentation,
    scene_document,
)
from .endpoint import WIRE_VERSION, wraps_refusal
from .launch import Session


def _parity_result(op, response):
    if not wraps_refusal(op):
        return response
    ok, payload = response
    if ok:
        return payload
    message, items, *kind = payload
    error = UnsupportedError if kind == ["unsupported"] else SelectionError
    raise error(message, items=(FallbackItem(**item) for item in items))


class _Remote:
    def _start(self, spec, config, scene, roles, seed=None, options=None, render_options=None, graphics_variants=(), sensor_choices=None):
        from .. import __version__

        self._spec = spec
        self._cameras = {camera.name: camera for camera in scene.cameras}
        self._archive = None
        if not hasattr(self, "_host_nodes"):
            self._host_nodes = []
        self._session = Session(spec, config)
        try:
            response = self._session.call("open", WIRE_VERSION, __version__, sorted(roles), scene_document(scene), self.batch_size,
                                          None if self.device is None else str(self.device), seed, options or {}, render_options or {},
                                          list(graphics_variants), sensor_choices or {})
            self._lease, dt, subdt, self._sync_fields, selected_graphics, self._target_versions = _parity_result("open", response)
            self.configure(replace(self.render_plan, graphics_paths={
                name: tuple(path) for name, path in selected_graphics.items()}))
            self._session.steady_state()
            return dt, subdt
        except BaseException:
            self._session.close()
            raise

    def _call(self, op, *args, **kwargs):
        return _parity_result(op, self._session.call(op, self._lease, *args, **kwargs))

    @property
    def native(self):
        raise NotImplementedError("Native handles live in the simulator host and cannot cross the process boundary")

    def _close_host(self):
        try:
            # An owned process is closed by EOF on its parent pipe. In particular
            # don't wait on an RPC when the child is unresponsive.
            if self._session.client is not None and self._session.process is None:
                timeout = self._session.client.timeout
                self._session.client.timeout = 5. if timeout is None else min(timeout, 5.)
                self._call("close")
        except (ConnectionError, TimeoutError):
            pass
        finally:
            self._session.close()

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        options = {}
        if self.render_plan.camera_faces:
            self._cameras = self.render_cameras(scene)
            options["camera_faces"] = self.render_plan.camera_faces
        assets = (physics_assets, visual_assets, roles)
        if (self._archive is None or physics_assets is not self._archive[0][0]
                or visual_assets is not self._archive[0][1] or roles != self._archive[0][2]):
            self._archive = assets, archive_assets(self._spec, physics_assets, visual_assets, roles, target_versions=self._target_versions)
        from ..scene._codec import encode

        geometry = self.render_plan.backdrop_geometry
        backdrop = {key: encode(value) for key, value in geometry.items()}
        skies = {variant: encode(plan.backdrop_background) for variant, plan in self.render_plan.lighting.items()
                 if plan.backdrop_background is not None}
        report = self._call("build", pack_sample(sample), self._archive[1],
                            {cam: sorted(pairs) for cam, pairs in self.render_plan.routes.items()},
                            pack_lighting(self.render_plan.lighting),
                            pack_segmentation(getattr(self, "segmentation", None)),
                            sorted(self.native_inputs.report) if roles == {"render"} else (),
                            backdrop, skies, self._host_nodes, **options)
        if roles == {"render"}:
            self.configure(replace(self.render_plan, native=NativePlan(self.native_inputs.bindings, report)))

    def render(self, requests, mask=None):
        return self._render_chunks(requests, mask, self._draw)

    def _draw(self, requests, mask):
        return self._call("render", requests, mask=mask)

    def _render_chunks(self, requests, mask, draw):
        ceiling = self._session.max_frame_size
        # Leave room for framing and metadata. Ordinary replies still use one
        # call and retain their direct wire buffers.
        limit = ceiling - ceiling // 16
        sizes = {"rgb": 3, "rgb_debug": 3, "normals": 12}
        row_sizes = {cam: prod(self._cameras[cam].resolution) * sum(sizes.get(k, 4) for k in outputs)
                     for cam, outputs in requests.items()}
        per_row = sum(row_sizes.values())
        if per_row * self.batch_size <= limit:
            return draw(requests, mask)
        ids = mask_ids(None if mask is None else to_numpy(mask), self.batch_size)
        if per_row * len(ids) <= limit:
            return draw(requests, mask)
        # Reject before any draw (or render_synced scene update) if an
        # individual camera cannot fit, not just a combined camera group.
        for camera, size in row_sizes.items():
            if size > limit:
                raise ValueError(f"A single camera row exceeds the remote frame limit ({camera!r}); "
                                 "request fewer outputs per call")
        result = {}
        for camera, outputs in requests.items():
            request = {camera: outputs}
            size = row_sizes[camera]
            if size * len(ids) <= limit:
                result.update(draw(request, mask))
                continue
            take = limit // size
            batch_mask = np.zeros(self.batch_size, dtype=bool)
            joined = None
            for lo in range(0, len(ids), take):
                hi = min(lo + take, len(ids))
                batch_mask[ids[lo:hi]] = True
                images = draw(request, batch_mask)[camera]
                if joined is None:
                    joined = {key: np.empty((len(ids), *arr.shape[1:]), dtype=arr.dtype)
                              for key, arr in images.items()}
                for key, arr in images.items():
                    joined[key][lo:hi] = arr
                batch_mask[ids[lo:hi]] = False
            result[camera] = joined
        return result

    def update_scene(self, sample, mask=None):
        self._call("update_scene", pack_sample(sample), mask=mask)

    def update_render_lighting(self, sample):
        self._call("update_render_lighting", pack_sample(sample))

    def draw_debug(self, primitives, mask=None):
        self._call("draw_debug", [{f.name: (dict(p.env_rows) if f.name == "env_rows" else
                                           sorted(p.batched) if f.name == "batched" else
                                           dict(p.data) if f.name == "data" else getattr(p, f.name))
                                   for f in fields(DebugPrimitive)} for p in primitives], mask=mask)

    def read_native_options(self):
        return self._call("native_options")

    def render_adapter_decisions(self, sample, variants):
        return self._call("render_parity", pack_sample(sample), variants)

    def output_metadata(self, camera, output, renderer):
        return self._call("output_metadata", camera, output, renderer)


class RemoteRenderer(_Remote, Renderer):
    # Draws return stable buffers; the pipeline also checks actual ownership
    # so a WS reply view does not pin unrelated image planes.
    independent_render_outputs = True

    def __init__(self, spec, config, scene, *, num_envs, device, render_options=None, graphics_variants=()):
        super().__init__(num_envs=num_envs, device=device)
        self.capabilities = spec.render.capabilities
        self._host_start = spec, config, scene, self.roles
        self._host_render_options, self._host_graphics_variants = render_options, graphics_variants
        self._start(*self._host_start, render_options=render_options, graphics_variants=graphics_variants)

    def restart_from_sample(self, scene, sample, physics_assets, visual_assets):
        """Replace an owned renderer from the retained portable build sample."""
        if self._session.config.address is not None:
            raise ValueError("Only an owned renderer host can be restarted")
        self._close_host()
        self._start(*self._host_start, render_options=self._host_render_options,
                    graphics_variants=self._host_graphics_variants)
        try:
            self.build(scene, sample, physics_assets, visual_assets, self.roles)
        except BaseException:
            self._close_host()
            raise

    def native_element(self, name):
        if self.native_inputs.report.get(name, {}).get("status") == "built":
            raise NotImplementedError(f"Native element {name!r} lives in the renderer host")
        return super().native_element(name)

    def _sync_state(self, state):
        if self._sync_fields is not None:
            # A host can narrow its own transfer without changing Renderer.sync.
            return {name: {k: v for k, v in data.items() if k in self._sync_fields}
                    for name, data in state.items()}
        return state

    def reset_render_history(self):
        self._call("reset_render_history")

    def sync(self, state, mask=None):
        self._call("sync", self._sync_state(state), mask=mask)

    def render_synced(self, state, requests, *, mask, lighting=None, cameras=None):
        # On an oversized image call, stage updates once and synchronize the
        # whole selected state before the first chunk, as with standalone sync.
        payload = (self._sync_state(state), mask, pack_sample(lighting) if lighting is not None else None,
                   pack_sample(cameras) if cameras is not None else None)

        def draw(requests, rows):
            nonlocal payload
            if payload is None:
                return self._draw(requests, rows)
            result = self._call("render_synced", requests, rows, *payload)
            payload = None
            return result

        return self._render_chunks(requests, mask, draw)

    def close(self):
        self._close_host()


@dataclass(slots=True)
class _HostCaches:
    state: dict | None = None
    sensors: dict | None = None
    nodes: dict | None = None

    def drop(self, *, state=True, sensors=True, nodes=True):
        if state:
            self.state = None
        if sensors:
            self.sensors = None
        if nodes:
            self.nodes = None


@dataclass(slots=True)
class _Interval:
    ticks: int
    dt: float
    return_state: bool
    targets: list | None
    elapsed: Iterator[float] | None = None

    def take_targets(self):
        if self.targets is None:
            return []
        pending, self.targets = self.targets, []
        return pending


class RemoteSimWorld(_Remote, SimWorld):
    hosted_physics = True

    def __init__(self, spec, config, scene, *, roles, num_envs, device, seed, options, render_options=None,
                 graphics_variants=(), sensor_choices=None):
        self.capabilities = spec.physics.capabilities
        super().__init__(scene, num_envs=num_envs, device=None, seed=seed, options=options)
        self.configure(replace(self.render_plan, roles=roles, backend_name=spec.name))
        self._host_start = spec, config, scene, roles, seed, options, render_options, graphics_variants, sensor_choices
        self._host_device = device
        self.device = device  # host constructor only; client tensors are NumPy/CPU
        self.world_timestep, self.world_subtimestep = self._start(
            spec, config, scene, roles, seed, options, render_options, graphics_variants, sensor_choices)
        self.device = None
        self._state_space = None
        self._index = {}
        self._host_caches = _HostCaches()
        self._pending_host_evidence = ()
        self._park_poses = {}
        self._has_host_sensors = bool(sensor_choices)
        self._host_sensor_spaces = {}
        self._host_nodes = []
        self._host_node_spaces, self._host_node_actions = {}, {}
        self._interval = None
        self._bound_contacts = {}

    def close(self):
        try:
            super().close()
        finally:
            self._close_host()

    def _loaded_parity(self, entity, view):
        return self._call("loaded_parity", entity, view)

    def restart_from_checkpoint(self, checkpoint):
        """Replace an owned physics lease and restore an L1 record onto the retained build sample.

        This does not retry an unacknowledged operation or recover simulator-private
        caches, solver RNG or sensor histories. The caller supplies a known checkpoint
        from this build. Recreate an attached host under its external supervisor instead.
        """
        if self._session.config.address is not None:
            raise ValueError("Only an owned physics host can be restarted from a checkpoint")
        if self._state_space is None or not isinstance(checkpoint, Mapping) or "physics" not in checkpoint:
            raise ValueError("Restart requires a previously built world and a record_state checkpoint")
        from ..state.compat import select

        def as_tree(space):
            return {key: as_tree(space[key]) for key in space.keys()} if hasattr(space, "keys") else space

        def validate(schema, value, path):
            if not isinstance(value, Mapping) or value.keys() != schema.keys():
                raise ValueError(f"Restart requires a full L1 checkpoint from this build: {path} fields differ")
            for key, field in schema.items():
                name = f"{path}/{key}"
                if isinstance(field, dict):
                    validate(field, value[key], name)
                elif np.shape(value[key]) != tuple(field.shape):
                    raise ValueError(f"Restart requires a full L1 checkpoint from this build: {name} shape differs")

        validate(select(as_tree(self.state_space)), checkpoint["physics"], "physics")
        sample = self.sampled_scene()
        self._close_host()
        # Restart refreshes state and sensors; node caches are dropped by node phases.
        self._host_caches.drop(nodes=False)
        self._compiled = False
        self.device = self._host_device
        try:
            self.world_timestep, self.world_subtimestep = self._start(*self._host_start)
        finally:
            self.device = None
        try:
            self.build(self.scene, sample, self.physics_assets, self.visual_assets, self.roles)
            self.prepare()
            self.compile()
            for name, (args, kwargs) in self._bound_contacts.items():
                self._call("contact_bind", name, *args, None, **kwargs)
            self.write_record_state(checkpoint)
            if self._has_host_sensors:
                self._host_sensor_spaces = self._call("sensor_bind", None)
            if self._host_nodes:
                self._host_node_actions.clear()
                self._host_node_spaces = self._node_phase("after_reload", mask=None)
            if self._has_host_sensors or self._host_nodes:
                self.after_reset()
            self._compiled = True
        except BaseException:
            self._close_host()
            raise

    def prepare(self, mask=None):
        self._call("prepare", mask=mask)

    def compile(self):
        report, deformable_rows, decisions, self._park_poses = self._call("compile")
        self._parity.record_deformable_provenance(deformable_rows)
        self._pending_host_evidence = tuple(FallbackItem(**item) for item in decisions)
        self.native_inputs.report.update({name: row for name, row in report.items()
                                    if row["status"] != "ignored" or name not in self.native_inputs.report})
        self._refresh_contract()

    def _physics_build_evidence(self, full):
        if not full:
            return ()
        items, self._pending_host_evidence = self._pending_host_evidence, ()
        # The host document replaces authored rest geometries with cache
        # references. Pair host evidence with our own authored plan, without
        # crossing the wire a second time or duplicating host decisions.
        authored = self._parity.deformable_plan()
        def key(item):
            return item.rule_id, item.subject_id, item.category

        host = {key(item): item for item in items}
        return (*tuple(host.pop(key(item), item) for item in authored), *host.values())

    def native_element(self, name):
        if not self._compiled or name not in self.native_inputs.report or self.native_inputs.report[name]["status"] != "built":
            return super().native_element(name)
        if self.render_pipeline is not None:
            for renderer, _ in self.render_pipeline._split_renderers():
                if name in _renderer_native_report(renderer):
                    return renderer.native_element(name)
        raise NotImplementedError(f"Native element {name!r} lives in the simulator host; see build_report() for its disposition")

    def _refresh_contract(self):
        # Describing spaces/layout only invalidates state readback.
        self._host_caches.drop(sensors=False, nodes=False)
        from ..assets.scaling import scale_ir

        self._state_space, index, scales = self._call("describe")
        self.record_built_assets({key: scale_ir(self.physics_assets[key].ir, factor, preserve_density=True)
                                  for key, factor in scales.items()}, scales)
        self._index = {k: EntityIndex(**v) for k, v in index.items()}

    def _node_phase(self, stage, **kwargs):
        if self._host_nodes:
            # Only hosted node lifecycle observations depend on this phase.
            self._host_caches.drop(state=False, sensors=False)
            return self._call("node_phase", stage, **kwargs)

    def reload(self, *, seed=None, mask=None, **kwargs):
        if mask is None or not self._compiled:
            self._pending_host_evidence = ()
        super().reload(seed=seed, mask=mask, **kwargs)
        self._host_node_actions.clear()
        self._node_phase("reload", seed=seed, mask=self._pending[2], **kwargs)

    def reload_stage2(self, *, seed=None, mask=None, **kwargs):
        super().reload_stage2(seed=seed, mask=mask, **kwargs)
        self._node_phase("reload_stage2", seed=seed, mask=self._pending[2], **kwargs)

    def after_reload(self, *, mask=None, **kwargs):
        effective_mask = self._pending[2] if self._pending else mask
        super().after_reload(mask=mask, **kwargs)
        if self._has_host_sensors:
            self._host_sensor_spaces = self._call("sensor_bind", mask)
            # Rebinding sensors replaces their observation contract only.
            self._host_caches.drop(state=False, nodes=False)
        if self._host_nodes:
            self._host_node_spaces = self._node_phase("after_reload", mask=effective_mask)

    def reset(self, *, seed=None, mask=None, **kwargs):
        super().reset(seed=seed, mask=mask, **kwargs)
        self._host_node_actions.clear()
        self._node_phase("reset", seed=seed, mask=mask, **kwargs)

    def after_reset(self, *, mask=None, **kwargs):
        self._node_phase("after_reset", mask=mask)
        if self._has_host_sensors:
            self._host_caches.state, self._host_caches.sensors = self._call("sensor_reset", mask)

    def _host_node_readings(self):
        self._session.check()
        if self._host_caches.nodes is None:
            self._host_caches.nodes = self._call("node_snapshot")
        return self._host_caches.nodes

    @contextmanager
    def control_interval(self, ticks, dt, *, defer_targets=False, return_state=False, fold=False):
        previous = self._interval
        self._interval = _Interval(ticks, dt, return_state, [] if defer_targets else None)
        try:
            with super().control_interval(ticks, dt):
                yield
        finally:
            self._interval = previous

    def _host_sensor_readings(self):
        self._session.check()
        if self._host_caches.sensors is None:
            self._host_caches.state, self._host_caches.sensors = self._call("sensor_snapshot")
        return self._host_caches.sensors

    def step(self):
        # WorldEnv calls step consecutively without any task hook between these
        # ticks. Use the existing host node pre/post path around that interval.
        interval = self._interval
        if interval is not None and interval.elapsed is not None:
            elapsed = next(interval.elapsed, None)
            if elapsed is not None:
                return elapsed
            interval.elapsed = None
        self._host_caches.drop()
        if interval is None and not self._has_host_sensors and not self._host_nodes:
            return self._call("step")
        actions, self._host_node_actions = self._host_node_actions, {}
        if interval is None:
            elapsed, snapshot, readings = self._call("control_interval", 1, self.world_timestep, actions, [], False)
            elapsed = elapsed[0]
        else:
            # State reads may flush ordinary deferred writes, never future switches.
            schedule = self._target_schedule
            extra = (schedule.pending + schedule.ramps,) if schedule is not None else ()
            elapsed, snapshot, readings = self._call("control_interval", interval.ticks, interval.dt, actions,
                                                     interval.take_targets(), interval.return_state, *extra)
            self._begin_target_period(interval.ticks if self._linear_targets else 0)
            interval.elapsed = iter(elapsed)
            elapsed = next(interval.elapsed)
        self._host_caches.nodes = readings
        if snapshot is not None:
            self._host_caches.state, self._host_caches.sensors = snapshot
        return elapsed

    @property
    def index(self):
        return self._index

    @property
    def state_space(self):
        if self._state_space is None:
            raise RuntimeError("Build the hosted world before reading its state space")
        return self.overlay_controller_space(self._state_space)

    def state(self, mask=None):
        self._session.check()
        self._flush_interval_targets()
        if mask is None:
            if self._host_caches.state is None:
                self._host_caches.state = self._call("state")
            state = self._host_caches.state
        elif self._host_caches.state is not None:
            ids = self.env_ids(mask)
            state = {entity: {key: value[ids] for key, value in data.items()}
                     for entity, data in self._host_caches.state.items()}
        else:
            state = self._call("state", mask=mask)
        return self.overlay_controller_state(state, mask)

    def write_state(self, fields, mask=None):
        native, commit = self.stage_controller_write(fields, mask)
        # Refuse topology changes before the RPC so callers see SelectionError, not RemoteError.
        for name, mode in self.slot_modes.items():
            if mode == "reload" and f.SLOT_CHOICE in native.get(name, {}):
                self.check_reload_choice(name, native[name][f.SLOT_CHOICE])
        if native:
            self._flush_interval_targets()
            self._host_caches.drop()
            self._call("write_state", native, mask=mask)
        commit()

    def _flush_interval_targets(self):
        if self._interval is not None and self._interval.targets:
            for target, options in self._interval.take_targets():
                self._call("set_actuator_targets", *target, **options)

    def bind_actuator_actions(self, entity, kind, names):
        from ..world.actuator_binding import ActuatorAdmission

        return tuple(ActuatorAdmission.from_dict(row) for row in self._call('bind_actuator_actions', entity, kind, names))

    def set_named_actuator_targets(self, entity, kind, names, values, mask=None):
        self._flush_interval_targets()
        self._call('set_named_actuator_targets', entity, kind, names, values, mask=mask)
        self._host_caches.drop(sensors=False)

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        interval = self._interval
        if interval is not None and interval.targets is not None:
            # Validate before queuing so a bad action raises at the setter,
            # not after later hooks or as a remote solver-step error.
            if (field := f.ACTUATOR_TARGET_FIELDS.get(kind)) is None:
                raise ValueError(f"Unknown actuator target kind {kind!r}")
            actuators = self.asset_ir(entity).actuators
            matching = tuple(i for i, a in enumerate(actuators) if a.command_kind == kind)
            ids = matching if actuator_ids is None else tuple(actuator_ids)
            if any(not isinstance(i, (int, np.integer)) or i not in matching for i in ids) or len(set(ids)) != len(ids):
                raise ValueError(f"Invalid {kind} actuator IDs for {entity!r}")
            selected = None if mask is None else np.array(to_numpy(mask), copy=True)
            count = self.batch_size if selected is None else len(mask_ids(selected, self.batch_size))
            packed = np.array(to_numpy(values), copy=True)
            dtype = self._state_space[entity][field].dtype if ids else np.float32
            with np.errstate(over="ignore", invalid="ignore"):
                if packed.shape != (count, len(ids)) or not np.isfinite(packed.astype(dtype, copy=False)).all():
                    raise ValueError("Expected finite actuator values with shape (selected rows, selected actuators)")
            interval.targets.append(((entity, kind, packed), dict(actuator_ids=ids, mask=selected)))
        else:
            self._call("set_actuator_targets", entity, kind, values, actuator_ids=actuator_ids, mask=mask)
        # Target writes change state and node reads, but not sampled sensor readings.
        self._host_caches.drop(sensors=False)

    def seed_rng(self, seeds, mask=None):
        self._call("seed_rng", seeds, mask=mask)

    def bind_deformable_attachments(self, mask=None):
        self._call("bind_deformable_attachments", mask=mask)

    def reset_envs(self, mask=None):
        self._host_caches.drop()
        self._call("reset_envs", mask=mask)

    def _validate_reset_sample(self, sample):
        # Only Genesis distributed deformable placements need this preflight.
        # The host owns the effective grid. Validate before the client merges
        # the sample or sends a reset, not in the later mutation RPC.
        if self.backend_name == "genesis" and self.scene.deformables:
            from ..scene.dist import Dist

            if any(isinstance(spec.pose, Dist) and spec.name in sample.values for spec in self.scene.deformables):
                self._call("validate_reset_sample", pack_sample(sample))

    def apply_reset_sample(self, sample, mask=None):
        self._call("apply_reset_sample", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)

    def slot_parking_pose(self, slot, choice, nrows):
        return np.broadcast_to(self._park_poses[slot][choice], (nrows, 7)).copy()

    def park_slot_choice(self, slot, choice, pose, mask):
        # Parking changes canonical state; observation caches refresh in the node/sensor phases.
        self._host_caches.drop(sensors=False, nodes=False)
        self._call("park_slot_choice", slot, choice, pose, mask)

    def reload_envs(self, sample, mask=None):
        self._call("reload_envs", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)
        self._refresh_contract()
