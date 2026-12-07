"""Client adapters for the simulator roles; the composer retains scene and task state."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import fields
from math import prod

import numpy as np

from ..scene.alternatives import SelectionError
from ..scene.parity import FallbackItem
from ..scene.sample import _mask_ids
from ..state import fields as f
from ..viz.api import DebugPrimitive, _numpy
from ..world.index import EntityIndex
from ..world.renderer import Renderer
from ..world.sim_world import SimWorld
from .documents import archive_assets, pack_lighting, pack_sample, pack_segmentation, scene_document
from .endpoint import _PARITY_OPS, _WIRE
from .launch import Session


_TARGET_FIELD = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}


def _parity_result(op, response):
    if op not in _PARITY_OPS:
        return response
    ok, payload = response
    if ok:
        return payload
    message, items = payload
    raise SelectionError(message, items=(FallbackItem(**item) for item in items))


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
            response = self._session.call("open", _WIRE, __version__, sorted(roles), scene_document(scene), self.batch_size,
                                          None if self.device is None else str(self.device), seed, options or {}, render_options or {},
                                          list(graphics_variants), sensor_choices or {})
            self._lease, dt, subdt, self._sync_fields, selected_graphics, self._target_versions = _parity_result("open", response)
            self.graphics_paths = {name: tuple(path) for name, path in selected_graphics.items()}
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
        assets = (physics_assets, visual_assets, roles)
        if (self._archive is None or physics_assets is not self._archive[0][0]
                or visual_assets is not self._archive[0][1] or roles != self._archive[0][2]):
            self._archive = assets, archive_assets(self._spec, physics_assets, visual_assets, roles, target_versions=self._target_versions)
        from ..scene._codec import encode

        geometry = getattr(self, "_backdrop_geometry", {})
        backdrop = {key: encode(value) for key, value in geometry.items()}
        skies = {variant: encode(plan.backdrop_background) for variant, plan in getattr(self, "_lighting_plans", {}).items()
                 if plan.backdrop_background is not None}
        report = self._call("build", pack_sample(sample), self._archive[1],
                            {cam: sorted(pairs) for cam, pairs in getattr(self, "_render_routes", {}).items()},
                            pack_lighting(getattr(self, "_lighting_plans", {})),
                            pack_segmentation(getattr(self, "segmentation", None)),
                            sorted(getattr(self, "_native_report", ())) if roles == {"render"} else (),
                            backdrop, skies, self._host_nodes)
        if roles == {"render"}:
            self._native_report = report

    def render(self, requests, mask=None):
        return self._render_chunks(requests, mask, self._draw)

    def _draw(self, requests, mask):
        return self._call("render", requests, mask=mask)

    def _render_chunks(self, requests, mask, draw):
        # UniEnv's default frame ceiling is 256 MiB. Chunk rows only when the
        # response would exceed it; ordinary requests preserve the direct wire buffers.
        sizes = {"rgb": 3, "rgb_debug": 3, "normals": 12}
        row_bytes = sum(prod(self._cameras[cam].resolution) * sum(sizes.get(k, 4) for k in outputs)
                        for cam, outputs in requests.items())
        limit = 240 * 1024**2
        if not row_bytes or row_bytes * self.batch_size <= limit:
            return draw(requests, mask)
        ids = _mask_ids(None if mask is None else _numpy(mask), self.batch_size)
        if row_bytes * len(ids) <= limit:
            return draw(requests, mask)
        take = limit // row_bytes
        if take == 0:
            raise ValueError("A single camera row exceeds the remote frame limit; request fewer outputs per call")
        batch_mask = np.zeros(self.batch_size, dtype=bool)
        result = None
        for lo in range(0, len(ids), take):
            hi = min(lo + take, len(ids))
            batch_mask[ids[lo:hi]] = True
            frame = draw(requests, batch_mask)
            if result is None:
                result = {cam: {key: np.empty((len(ids), *a.shape[1:]), dtype=a.dtype)
                                for key, a in images.items()} for cam, images in frame.items()}
            for cam, images in frame.items():
                for key, arr in images.items():
                    result[cam][key][lo:hi] = arr
            batch_mask[ids[lo:hi]] = False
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

    def _remote_native_options(self):
        return self._call("native_options")

    def _parity_render_decisions(self, sample, variants):
        return self._call("render_parity", pack_sample(sample), variants)

    def output_metadata(self, camera, output, renderer):
        return self._call("output_metadata", camera, output, renderer)


class RemoteRenderer(_Remote, Renderer):
    # Draws return stable buffers; the pipeline also checks actual ownership
    # so a WS reply view does not pin unrelated image planes.
    _independent_render_outputs = True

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
        if getattr(self, "_native_report", {}).get(name, {}).get("status") == "built":
            raise NotImplementedError(f"Native element {name!r} lives in the renderer host")
        return super().native_element(name)

    def _sync_state(self, state):
        if self._sync_fields is not None:
            # A host can narrow its own transfer without changing Renderer.sync.
            return {name: {k: v for k, v in data.items() if k in self._sync_fields}
                    for name, data in state.items()}
        return state

    def sync(self, state, mask=None):
        self._call("sync", self._sync_state(state), mask=mask)

    def _sync_render(self, state, requests, mask=None):
        pending = True

        def draw(requests, chunk_mask):
            nonlocal pending
            if pending:
                pending = False
                return self._call("sync_render", self._sync_state(state), mask, requests, mask=chunk_mask)
            return self._draw(requests, chunk_mask)

        return self._render_chunks(requests, mask, draw)

    def _render_synced(self, state, requests, *, mask, lighting, cameras):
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


class RemoteSimWorld(_Remote, SimWorld):
    hosted_physics = True

    def __init__(self, spec, config, scene, *, roles, num_envs, device, seed, options, render_options=None,
                 graphics_variants=(), sensor_choices=None):
        self.capabilities = spec.physics.capabilities
        super().__init__(scene, num_envs=num_envs, device=None, seed=seed, options=options)
        self.roles = roles
        self._host_start = spec, config, scene, roles, seed, options, render_options, graphics_variants, sensor_choices
        self._host_device = device
        self.device = device  # host constructor only; client tensors are NumPy/CPU
        self.world_timestep, self.world_subtimestep = self._start(
            spec, config, scene, roles, seed, options, render_options, graphics_variants, sensor_choices)
        self.device = None
        self._state_space = None
        self._index = {}
        self._state_cache = None
        self._has_host_sensors = bool(sensor_choices)
        self._host_sensor_spaces, self._sensor_cache = {}, None
        self._bound_contacts = {}
        self._host_node_spaces, self._host_node_actions, self._host_node_cache = {}, {}, None
        self._interval = None
        self._interval_results = None
        self._interval_targets = None
        self._interval_state = False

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
        self._state_cache = self._sensor_cache = None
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
            for name, args in self._bound_contacts.items():
                self._call("contact_bind", name, *args, None)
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
        report, self._host_deformable_report, self._host_physics_decisions = self._call("compile")
        self._native_report.update({name: row for name, row in report.items()
                                    if row["status"] != "ignored" or name not in self._native_report})
        self._refresh_contract()

    def _deformable_report(self):
        return getattr(self, "_host_deformable_report", None) or super()._deformable_report()

    def _physics_adapter_decisions(self):
        return tuple(FallbackItem(**item) for item in getattr(self, "_host_physics_decisions", ()))

    def native_element(self, name):
        if not self._compiled or name not in self._native_report or self._native_report[name]["status"] != "built":
            return super().native_element(name)
        if self.render_pipeline is not None:
            for renderer, _ in self.render_pipeline._split_renderers():
                if name in getattr(renderer, "_native_report", {}):
                    return renderer.native_element(name)
        raise NotImplementedError(f"Native element {name!r} lives in the simulator host; see build_report() for its disposition")

    def _refresh_contract(self):
        self._state_cache = None
        from ..assets._scale import scale_ir

        self._state_space, index, *scales = self._call("describe")
        self._built_asset_scales = scales[0] if scales else {}
        self._host_build_report = scales[1] if len(scales) > 1 else {}
        self._built_asset_irs = {key: scale_ir(self.physics_assets[key].ir, factor, preserve_density=True)
                                 for key, factor in self._built_asset_scales.items()}
        self._index = {k: EntityIndex(**v) for k, v in index.items()}

    def build_report(self):
        # Keep client-owned sensor/provider provenance; expose additional
        # diagnostics produced by the simulator on the host.
        from copy import deepcopy

        report = {**deepcopy(getattr(self, "_host_build_report", {})), **super().build_report()}
        if "isaac_parity" in report:
            report["isaac_parity"] = [item for item in report["decisions"]
                                     if item["rule_id"].startswith(("physics.isaac.", "output.isaac."))]
        return report

    def _node_phase(self, stage, **kwargs):
        if self._host_nodes:
            self._host_node_cache = None
            return self._call("node_phase", stage, **kwargs)

    def reload(self, *, seed=None, mask=None, **kwargs):
        if mask is None or not self._compiled:
            self._host_deformable_report, self._host_physics_decisions = None, ()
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
            self._sensor_cache = None
        if self._host_nodes:
            self._host_node_spaces = self._node_phase("after_reload", mask=effective_mask)

    def reset(self, *, seed=None, mask=None, **kwargs):
        super().reset(seed=seed, mask=mask, **kwargs)
        self._host_node_actions.clear()
        self._node_phase("reset", seed=seed, mask=mask, **kwargs)

    def after_reset(self, *, mask=None, **kwargs):
        self._node_phase("after_reset", mask=mask)
        if self._has_host_sensors:
            self._state_cache, self._sensor_cache = self._call("sensor_reset", mask)

    def _host_node_readings(self):
        self._session.check()
        if self._host_node_cache is None:
            self._host_node_cache = self._call("node_snapshot")
        return self._host_node_cache

    @contextmanager
    def _sensor_interval(self, ticks, dt, *, defer_targets=False, return_state=False):
        previous = self._interval, self._interval_results, self._interval_targets, self._interval_state
        self._interval, self._interval_results = (ticks, dt), None
        self._interval_targets = [] if defer_targets else None
        self._interval_state = return_state
        try:
            yield
        finally:
            self._interval, self._interval_results, self._interval_targets, self._interval_state = previous

    def _host_sensor_readings(self):
        self._session.check()
        if self._sensor_cache is None:
            self._state_cache, self._sensor_cache = self._call("sensor_snapshot")
        return self._sensor_cache

    def step(self):
        # WorldEnv calls step consecutively without any task hook between these
        # ticks. Use the existing host node pre/post path around that interval.
        if self._interval is not None and self._interval_results is not None:
            elapsed = next(self._interval_results, None)
            if elapsed is not None:
                return elapsed
            self._interval_results = None
        self._state_cache = self._sensor_cache = self._host_node_cache = None
        if self._interval is None and not self._has_host_sensors and not self._host_nodes:
            return self._call("step")
        actions, self._host_node_actions = self._host_node_actions, {}
        if self._interval is None:
            elapsed, snapshot, readings = self._call("step", self.world_timestep, self.world_timestep, actions)
        else:
            ticks, dt = self._interval
            targets = self._interval_targets or []
            if self._interval_targets is not None:
                self._interval_targets = []
            elapsed, snapshot, readings = self._call("control_interval", ticks, dt, actions, targets, self._interval_state)
            self._interval_results = iter(elapsed)
            elapsed = next(self._interval_results)
        self._host_node_cache = readings
        if snapshot is not None:
            self._state_cache, self._sensor_cache = snapshot
        return elapsed

    @property
    def index(self):
        return self._index

    @property
    def state_space(self):
        if self._state_space is None:
            raise RuntimeError("Build the hosted world before reading its state space")
        return self._with_controller_space(self._state_space)

    def state(self, mask=None):
        self._session.check()
        self._flush_interval_targets()
        if mask is None:
            if self._state_cache is None:
                self._state_cache = self._call("state")
            state = self._state_cache
        elif self._state_cache is not None:
            ids = self._ids(mask)
            state = {entity: {key: value[ids] for key, value in data.items()}
                     for entity, data in self._state_cache.items()}
        else:
            state = self._call("state", mask=mask)
        return self._with_controller_state(state, mask)

    def write_state(self, fields, mask=None):
        native, commit = self._stage_controller_write(fields, mask)
        if native:
            self._flush_interval_targets()
            self._state_cache = self._sensor_cache = self._host_node_cache = None
            self._call("write_state", native, mask=mask)
        commit()

    def _flush_interval_targets(self):
        if self._interval_targets:
            pending, self._interval_targets = self._interval_targets, []
            for target, options in pending:
                self._call("set_actuator_targets", *target, **options)

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        if self._interval_targets is not None:
            # Validate before queuing so a bad action raises at the setter,
            # not after later hooks or as a remote solver-step error.
            if (field := _TARGET_FIELD.get(kind)) is None:
                raise ValueError(f"Unknown actuator target kind {kind!r}")
            actuators = self.asset_ir(entity).actuators
            matching = tuple(i for i, a in enumerate(actuators) if a.kind == kind)
            ids = matching if actuator_ids is None else tuple(actuator_ids)
            if any(not isinstance(i, (int, np.integer)) or i not in matching for i in ids) or len(set(ids)) != len(ids):
                raise ValueError(f"Invalid {kind} actuator IDs for {entity!r}")
            selected = None if mask is None else np.array(_numpy(mask), copy=True)
            count = self.batch_size if selected is None else len(_mask_ids(selected, self.batch_size))
            packed = np.array(_numpy(values), copy=True)
            dtype = self._state_space[entity][field].dtype if ids else np.float32
            with np.errstate(over="ignore", invalid="ignore"):
                if packed.shape != (count, len(ids)) or not np.isfinite(packed.astype(dtype, copy=False)).all():
                    raise ValueError("Expected finite actuator values with shape (selected rows, selected actuators)")
            self._interval_targets.append(((entity, kind, packed), dict(actuator_ids=ids, mask=selected)))
        else:
            self._call("set_actuator_targets", entity, kind, values, actuator_ids=actuator_ids, mask=mask)
        self._state_cache = self._host_node_cache = None

    def seed_rng(self, seeds, mask=None):
        self._call("seed_rng", seeds, mask=mask)

    def bind_deformable_attachments(self, mask=None):
        self._call("bind_deformable_attachments", mask=mask)

    def reset_envs(self, mask=None):
        self._state_cache = self._sensor_cache = self._host_node_cache = None
        self._call("reset_envs", mask=mask)

    def apply_reset_sample(self, sample, mask=None):
        self._call("apply_reset_sample", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)

    def park_slot_choice(self, slot, choice, pose, mask):
        self._state_cache = None
        self._call("park_slot_choice", slot, choice, pose, mask)

    def reload_envs(self, sample, mask=None):
        self._call("reload_envs", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)
        self._refresh_contract()
