"""Client adapters for the simulator roles; the composer retains scene and task state."""
from __future__ import annotations

from dataclasses import fields


from ..viz.api import DebugPrimitive
from ..world.index import EntityIndex
from ..world.renderer import Renderer
from ..world.sim_world import SimWorld
from .documents import archive_assets, pack_sample, scene_document
from .endpoint import _WIRE
from .launch import Session


class _Remote:
    def _start(self, spec, config, scene, roles, seed=None, options=None):
        from .. import __version__

        self._spec = spec
        self._session = Session(spec, config)
        try:
            self._lease, dt, subdt = self._session.call(
                "open", _WIRE, __version__, sorted(roles), scene_document(scene), self.batch_size,
                None if self.device is None else str(self.device), seed, options or {})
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
                    self._call("close")
            except (ConnectionError, TimeoutError):
                pass
            finally:
                self._session.close()

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._call("build", pack_sample(sample), archive_assets(self._spec, physics_assets, visual_assets, roles),
                   {cam: sorted(pairs) for cam, pairs in getattr(self, "_render_routes", {}).items()},
                   sorted(getattr(self, "_lighting_plans", {})))

    def render(self, requests, mask=None):
        return self._call("render", requests, mask=mask)

    def draw_debug(self, primitives, mask=None):
        self._call("draw_debug", [{f.name: (dict(p.env_rows) if f.name == "env_rows" else
                                           sorted(p.batched) if f.name == "batched" else
                                           dict(p.data) if f.name == "data" else getattr(p, f.name))
                                   for f in fields(DebugPrimitive)} for p in primitives], mask=mask)

    def output_metadata(self, camera, output, renderer):
        return self._call("output_metadata", camera, output, renderer)


class RemoteRenderer(_Remote, Renderer):
    def __init__(self, spec, config, scene, *, num_envs, device):
        super().__init__(num_envs=num_envs, device=device)
        self.capabilities = spec.render.capabilities
        self._start(spec, config, scene, self.roles)

    def sync(self, state, mask=None):
        self._call("sync", state, mask=mask)

    def update_scene(self, sample, mask=None):
        self._call("update_scene", pack_sample(sample), mask=mask)

    def close(self):
        self._close_host()


class RemoteSimWorld(_Remote, SimWorld):
    def __init__(self, spec, config, scene, *, roles, num_envs, device, seed, options):
        self.capabilities = spec.physics.capabilities
        super().__init__(scene, num_envs=num_envs, device=None, seed=seed, options=options)
        self.roles = roles
        self.device = device  # host constructor only; client tensors are NumPy/CPU
        self.world_timestep, self.world_subtimestep = self._start(spec, config, scene, roles, seed, options)
        self.device = None
        self._state_space = None
        self._index = {}
        self._state_cache = None

    def close(self):
        try:
            super().close()
        finally:
            self._close_host()

    def prepare(self, mask=None):
        self._call("prepare", mask=mask)

    def compile(self):
        self._call("compile")
        self._refresh_contract()

    def _refresh_contract(self):
        self._state_cache = None
        self._state_space, index = self._call("describe")
        self._index = {k: EntityIndex(**v) for k, v in index.items()}

    def step(self):
        self._state_cache = None
        return self._call("step")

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
            self._state_cache = None
            self._call("write_state", native, mask=mask)
        commit()

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        self._state_cache = None
        self._call("set_actuator_targets", entity, kind, values, actuator_ids=actuator_ids, mask=mask)

    def seed_rng(self, seeds, mask=None):
        self._call("seed_rng", seeds, mask=mask)

    def reset_envs(self, mask=None):
        self._state_cache = None
        self._call("reset_envs", mask=mask)

    def apply_reset_sample(self, sample, mask=None):
        self._call("apply_reset_sample", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)

    def park_slot_choice(self, slot, choice, pose, mask):
        self._state_cache = None
        self._call("park_slot_choice", slot, choice, pose, mask)

    def reload_envs(self, sample, mask=None):
        self._call("reload_envs", pack_sample(sample), pack_sample(self.sampled_scene()), mask=mask)
        self._refresh_contract()
