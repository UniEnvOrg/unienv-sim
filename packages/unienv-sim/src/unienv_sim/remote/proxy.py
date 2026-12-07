"""Client adapters for the simulator roles; the composer retains scene and task state."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import fields
from math import prod

import numpy as np

from ..scene.sample import _mask_ids
from ..viz.api import DebugPrimitive, _numpy
from ..world.index import EntityIndex
from ..world.renderer import Renderer
from ..world.sim_world import SimWorld
from .documents import archive_assets, pack_sample, pack_segmentation, scene_document
from .endpoint import _WIRE
from .launch import Session


class _Remote:
    def _start(self, spec, config, scene, roles, seed=None, options=None, render_options=None, graphics_variants=(), sensor_choices=None):
        from .. import __version__

        self._spec = spec
        self._cameras = {camera.name: camera for camera in scene.cameras}
        self._archive = None
        self._session = Session(spec, config)
        try:
            self._lease, dt, subdt, self._sync_fields, selected_graphics, self._target_versions = self._session.call(
                "open", _WIRE, __version__, sorted(roles), scene_document(scene), self.batch_size,
                None if self.device is None else str(self.device), seed, options or {}, render_options or {},
                list(graphics_variants), sensor_choices or {})
            self.graphics_paths = {name: tuple(path) for name, path in selected_graphics.items()}
            self._session.client.timeout = config.call_timeout
            return dt, subdt
        except BaseException:
            self._session.close()
            raise

    def _call(self, op, *args, **kwargs):
        return self._session.call(op, self._lease, *args, **kwargs)

    @property
    def native(self):
        raise NotImplementedError("Native handles live in the simulator host and cannot cross the process boundary")

    def _close_host(self):
        if self._session.client is not None:
            try:
                # An owned process is also closed by EOF on its parent pipe. In
                # particular don't wait on an RPC when the child is unresponsive.
                if self._session.process is None:
                    # Bound close even if an attached listener stopped responding.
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
        self._call("build", pack_sample(sample), self._archive[1],
                   {cam: sorted(pairs) for cam, pairs in getattr(self, "_render_routes", {}).items()},
                   sorted(getattr(self, "_lighting_plans", {})), pack_segmentation(getattr(self, "segmentation", None)),
                   backdrop, skies)

    def render(self, requests, mask=None):
        # UniEnv's default frame ceiling is 256 MiB. Chunk rows only when the
        # response would exceed it; ordinary requests preserve the direct wire buffers.
        sizes = {"rgb": 3, "rgb_debug": 3, "normals": 12}
        row_bytes = sum(prod(self._cameras[cam].resolution) * sum(sizes.get(k, 4) for k in outputs)
                        for cam, outputs in requests.items())
        limit = 240 * 1024**2
        if not row_bytes or row_bytes * self.batch_size <= limit:
            return self._call("render", requests, mask=mask)
        ids = _mask_ids(None if mask is None else _numpy(mask), self.batch_size)
        if row_bytes * len(ids) <= limit:
            return self._call("render", requests, mask=mask)
        take = limit // row_bytes
        if take == 0:
            raise ValueError("A single camera row exceeds the remote frame limit; request fewer outputs per call")
        batch_mask = np.zeros(self.batch_size, dtype=bool)
        result = None
        for lo in range(0, len(ids), take):
            hi = min(lo + take, len(ids))
            batch_mask[ids[lo:hi]] = True
            frame = self._call("render", requests, mask=batch_mask)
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

    def output_metadata(self, camera, output, renderer):
        return self._call("output_metadata", camera, output, renderer)


class RemoteRenderer(_Remote, Renderer):
    def __init__(self, spec, config, scene, *, num_envs, device, render_options=None, graphics_variants=()):
        super().__init__(num_envs=num_envs, device=device)
        self.capabilities = spec.render.capabilities
        self._start(spec, config, scene, self.roles, render_options=render_options, graphics_variants=graphics_variants)

    def sync(self, state, mask=None):
        if self._sync_fields is not None:
            # A host can narrow its own transfer without changing Renderer.sync.
            state = {name: {k: v for k, v in data.items() if k in self._sync_fields}
                     for name, data in state.items()}
        self._call("sync", state, mask=mask)

    def close(self):
        self._close_host()


class RemoteSimWorld(_Remote, SimWorld):
    def __init__(self, spec, config, scene, *, roles, num_envs, device, seed, options, render_options=None,
                 graphics_variants=(), sensor_choices=None):
        self.capabilities = spec.physics.capabilities
        super().__init__(scene, num_envs=num_envs, device=None, seed=seed, options=options)
        self.roles = roles
        self.device = device  # host constructor only; client tensors are NumPy/CPU
        self.world_timestep, self.world_subtimestep = self._start(
            spec, config, scene, roles, seed, options, render_options, graphics_variants, sensor_choices)
        self.device = None
        self._state_space = None
        self._index = {}
        self._state_cache = None
        self._has_host_sensors = bool(sensor_choices)
        self._host_sensor_spaces, self._sensor_cache = {}, None
        self._interval = None

    def close(self):
        try:
            super().close()
        finally:
            self._close_host()

    def prepare(self, mask=None):
        self._call("prepare", mask=mask)

    def compile(self):
        self._native_report = self._call("compile")
        self._refresh_contract()

    def native_element(self, name):
        if not self._compiled or name not in self._native_report or self._native_report[name]["status"] != "built":
            return super().native_element(name)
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

        return {**deepcopy(getattr(self, "_host_build_report", {})), **super().build_report()}

    def after_reload(self, *, mask=None, **kwargs):
        super().after_reload(mask=mask, **kwargs)
        if self._has_host_sensors:
            self._host_sensor_spaces = self._call("sensor_bind", mask)
            self._sensor_cache = None

    def after_reset(self, *, mask=None, **kwargs):
        if self._has_host_sensors:
            self._state_cache, self._sensor_cache = self._call("sensor_reset", mask)

    @contextmanager
    def _sensor_interval(self, ticks, dt):
        previous, self._interval = self._interval, (ticks, dt, 0)
        try:
            yield
        finally:
            self._interval = previous

    def _host_sensor_readings(self):
        if self._sensor_cache is None:
            self._state_cache, self._sensor_cache = self._call("sensor_snapshot")
        return self._sensor_cache

    def step(self):
        self._state_cache = self._sensor_cache = None
        if not self._has_host_sensors:
            return self._call("step")
        ticks, dt, index = self._interval or (1, self.world_timestep, 0)
        elapsed, snapshot = self._call("step", dt if index == 0 else None, dt if index == ticks - 1 else None)
        if self._interval is not None:
            self._interval = ticks, dt, (index + 1) % ticks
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
            self._state_cache = self._sensor_cache = None
            self._call("write_state", native, mask=mask)
        commit()

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        self._state_cache = None
        self._call("set_actuator_targets", entity, kind, values, actuator_ids=actuator_ids, mask=mask)

    def seed_rng(self, seeds, mask=None):
        self._call("seed_rng", seeds, mask=mask)

    def bind_deformable_attachments(self, mask=None):
        self._call("bind_deformable_attachments", mask=mask)

    def reset_envs(self, mask=None):
        self._state_cache = self._sensor_cache = None
        self._call("reset_envs", mask=mask)

    def apply_reset_sample(self, sample, mask=None):
        self._call("apply_reset_sample", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)

    def park_slot_choice(self, slot, choice, pose, mask):
        self._state_cache = None
        self._call("park_slot_choice", slot, choice, pose, mask)

    def reload_envs(self, sample, mask=None):
        self._call("reload_envs", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)
        self._refresh_contract()
