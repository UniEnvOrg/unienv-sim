"""Private simulator RPC adapter over UniEnv's public transformation proxy."""
from __future__ import annotations

from concurrent.futures import Future
from contextlib import nullcontext
from dataclasses import asdict, replace
from functools import partial
from math import isfinite
from queue import Queue
from threading import Event, get_ident
from typing import Callable, NamedTuple
from uuid import uuid4

from unienv_interface.transformations.transformation import DataTransformation

from .. import __version__
from ..assets.runtime_overrides import bind_overrides
from ..errors import SelectionError, UnsupportedError
from ..plugins.registry import load_symbol
from ..scene.spec import SceneSpec, _group_physics_options
from ..state.arrays import to_numpy
from ..state.layout import split_slot_assets
from ..viz.api import DebugPrimitive
from ..world.native_elements import plan_native
from ..world.native_options import effective_native_options, physics_options
from ..world.plans import NativePlan, PhysicsPlan
from ..world.capabilities import resolve_slot_modes
from .components import HostComponents
from .documents import open_assets, open_lighting, open_sample, open_segmentation
from .nodes import HostNodes
from .sensors import HostSensors

# Simulator protocol: the explicitly allowed operations and reply framing are in _OPS.
WIRE_VERSION = 23


class MainThread:
    """Blender and Kit must be initialized and driven on the host's main thread."""

    def __init__(self):
        self.tasks = Queue()
        self.owner = get_ident()

    def call(self, fn, *args):
        if get_ident() == self.owner:
            return fn(*args)
        result = Future()
        self.tasks.put((result, fn, args))
        return result.result()

    def run_one(self, timeout=None):
        result, fn, args = self.tasks.get(timeout=timeout)
        try:
            result.set_result(fn(*args))
        except BaseException as exc:
            result.set_exception(exc)


class LeasedEndpoint(DataTransformation):
    """Main-thread execution and ownership shared by native host services."""

    has_inverse = False
    _lease_name = "simulator"

    def __init__(self, spec, executor):
        self.spec, self.executor = spec, executor
        self.obj = self.lease = None

    def get_target_space_from_source(self, source_space):
        return None

    def serialize(self, source_space=None):
        raise NotImplementedError

    @classmethod
    def deserialize_from(cls, json_data, source_space=None):
        raise NotImplementedError

    def transform(self, source_space, data):
        op, args, kw = data
        return self.executor.call(self.dispatch, op, args, kw)

    def dispatch(self, op, args, kw):
        if op != "open":
            if self.lease is None or not args or args[0] != self.lease:
                raise RuntimeError(f"This client does not own the {self._lease_name} lease")
            args = args[1:]
        return self._dispatch(op, args, kw)

    def close(self):
        if self.obj is not None:
            self.executor.call(self._close)

    def __del__(self):
        # UniEnv's factory owns explicit close. GC may finalize after the main
        # executor was stopped, or on the executor itself while it builds the
        # next lease. Don't schedule native work from a finalizer.
        pass

    def _close(self):
        obj, self.obj = self.obj, None
        self.lease = None
        if obj is not None:
            obj.close()


def _forward(method, endpoint, *args, target="obj", **kw):
    return getattr(getattr(endpoint, target), method)(*args, **kw)


def _with_sample(method, endpoint, sample, *args, **kw):
    return _forward(method, endpoint, open_sample(sample), *args, **kw)


def _with_retained_sample(method, endpoint, sample, retained, *args, **kw):
    sample = open_sample(sample)
    if method == "apply_reset_sample":
        endpoint.obj._validate_reset_sample(sample)
    endpoint.obj.adopt_scene_sample(open_sample(retained))
    return _forward(method, endpoint, sample, *args, **kw)


class _Op(NamedTuple):
    handler: Callable
    role: str | None = None
    wrap_refusal: bool = False
    needs: str | None = None


class DisposableAssetAudit:
    """One terminal capture per owned host, even across factory leases."""

    def __init__(self):
        self._consumed = Event()

    def require_live(self):
        if self._consumed.is_set():
            raise RuntimeError("The disposable RepX audit has consumed this host")

    def consume(self):
        # Called by Endpoint dispatch on the host's main thread, before any
        # native operation. A capture that raises can also leave Kit unusable.
        self.require_live()
        self._consumed.set()

    def endpoint(self, endpoint, spec, executor):
        # The remote factory runs on another thread and can create a new
        # endpoint after a disconnect. Dispatch also checks before opening.
        self.require_live()
        return endpoint(spec, executor, asset_audit=self)


class Endpoint(LeasedEndpoint):
    def __init__(self, spec, executor, *, asset_audit=None):
        super().__init__(spec, executor)
        self._asset_audit = asset_audit
        self.roles = frozenset()
        self.sensors = self.components = self.nodes = None
        self.sensor_choices = {}

    def transform(self, source_space, data):
        op, args, kw = data
        if not wraps_refusal(op):
            return super().transform(source_space, data)
        try:
            return True, super().transform(source_space, data)
        except SelectionError as exc:
            payload = (str(exc), [item.to_metadata() for item in exc.items])
            return False, (*payload, "unsupported") if isinstance(exc, UnsupportedError) else payload

    def _dispatch(self, op, args, kw):
        if self._asset_audit is not None and op != "close":
            self._asset_audit.require_live()
        entry = _OPS.get(op)
        if (entry is None
                or (entry.role == "render_only" and self.roles != {"render"})
                or (entry.role not in (None, "render_only") and entry.role not in self.roles)
                or (entry.needs is not None and getattr(self, entry.needs) is None)):
            raise ValueError(f"Operation {op!r} is not supported by hosted roles {sorted(self.roles)}")
        return entry.handler(self, *args, **kw)

    def _close(self):
        self.sensors = self.components = self.nodes = None
        self.sensor_choices = {}
        super()._close()

    def _control_interval(self, ticks, dt, actions, targets, return_state, scheduled=()):
        if type(ticks) is not int or ticks < 1 or not isfinite(dt) or dt <= 0:
            raise ValueError("Expected a positive hosted control interval and tick count")
        for target, options in targets:
            self.obj.set_actuator_targets(*target, **options)
        # Host-placed stock writers must stage into the same interval as
        # client-side releases, before any physics tick runs.
        scope = self.obj.control_interval(ticks, dt) if scheduled or self.obj._linear_targets else nullcontext()
        with scope:
            if self.nodes is not None:
                self.nodes.actions(actions)
                self.nodes.phase("pre_environment_step", dt=dt)
            if self.sensors is not None:
                self.sensors.phase("pre", dt)
            for actuators, values, switch in scheduled:
                self.obj.stage_targets(actuators, values, switch_tick=switch)
            elapsed = [self.obj.step() for _ in range(ticks)]
        if self.nodes is not None:
            self.nodes.phase("post_environment_step", dt=dt)
        if self.sensors is not None:
            self.sensors.phase("post", dt)
            snapshot = self.sensors.snapshot()
        else:
            snapshot = (self.obj.state(), None) if return_state else None
        return elapsed, snapshot, self.nodes.observations() if self.nodes is not None else None

    def _compile(self):
        obj = self.obj
        obj._compile_stage()
        # Build already installed the client's sampled scene. Use the native
        # layout and effective scales to apply the same initializer as locally.
        obj.write_initial_state(obj.env_ids(None), None)
        items = obj._finish_build()
        park_poses = {slot: [to_numpy(obj.slot_parking_pose(slot, i, 1))[0]
                             for i in range(len(obj.slot_specs[slot].choices))]
                      for slot, mode in obj.slot_modes.items() if mode == "park"}
        return (obj.native_inputs.report, obj._parity.deformable_wire_rows(),
                [item.to_metadata() for item in items], park_poses)

    def _sensor_reset(self, *args, **kw):
        self.sensors.reset(*args, **kw)
        return self.sensors.snapshot()

    def _node_phase(self, stage, *rest, **kw):
        if stage not in {"reload", "reload_stage2", "after_reload", "reset", "after_reset"} or rest:
            raise ValueError("Invalid hosted node lifecycle phase")
        self.nodes.phase(stage, **kw)
        return self.nodes.spaces() if stage == "after_reload" else None

    def _render(self, *args, **kw):
        if self.nodes is not None and self.roles == {"render"}:
            self.nodes.before_render(*args, **kw)
        return self.obj.render(*args, **kw)

    def _render_synced(self, requests, render_mask, state, state_mask, lighting, cameras):
        lighting = open_sample(lighting) if lighting is not None else None
        cameras = open_sample(cameras) if cameras is not None else None
        if lighting is not None:
            self.obj.update_render_lighting(lighting)
        if cameras is not None:
            self.obj.update_scene(cameras)
        self.obj.sync(state, mask=state_mask)
        return self._render(requests, mask=render_mask)

    def _draw_debug(self, primitives, *args, **kw):
        primitives = tuple(DebugPrimitive(**{**d, "batched": frozenset(d["batched"])}) for d in primitives)
        return self.obj.draw_debug(primitives, *args, **kw)

    def _loaded_parity(self, entity, view):
        """Audit-only native views; neutral_drives mutates ctrl, and RepX consumes the world."""
        if not isinstance(entity, str) or not isinstance(view, str):
            raise ValueError("loaded_parity needs a bound entity and a supported observation")
        if view == "terminal_repx":
            if self._asset_audit is None or self.spec.name != "isaaclab":
                raise ValueError("RepX is forbidden on non-disposable simulator hosts")
            self._asset_audit.consume()
            from unienv_sim_isaaclab._repx import snapshot_disposable_kit_world

            return snapshot_disposable_kit_world(self.obj, entity)
        from ..assets._actuator_probe import native_effort
        from ..assets._loaded_model import (contact_evidence, link_poses, neutralize_unprobed_drives,
                                            snapshot, stepped_contact_evidence)
        from ..assets._probe_clock import loaded_clock
        from ..assets._soft_equality_probe import loaded_equalities

        if view == "solver_clock":
            return loaded_clock(self.obj, entity, read_solver=True)
        observations = {"model": snapshot, "poses": link_poses, "contacts": contact_evidence, "effort": native_effort,
                        "equalities": loaded_equalities, "clock": loaded_clock,
                        "neutral_drives": neutralize_unprobed_drives, "stepped_contacts": stepped_contact_evidence}
        if view not in observations:
            raise ValueError("loaded_parity needs a bound entity and a supported observation")
        return observations[view](self.obj, entity)

    def _native_options(self):
        return effective_native_options(self.obj)

    def _bind_actuator_actions(self, entity, kind, names):
        return [row.to_dict() for row in self.obj.bind_actuator_actions(entity, kind, names)]

    def _describe(self):
        return (self.obj.state_space, {key: asdict(value) for key, value in self.obj.index.items()},
                self.obj.built_asset_scales)

    def _open(self, wire, version, roles, scene, num_envs, device, seed, options, render_options=None, variants=(), sensor_choices=None):
        from ..world.renderer import Renderer

        if self.lease is not None:
            raise RuntimeError("Host already owns a simulator; use a separate host for another world")
        if wire != WIRE_VERSION or version != __version__:
            raise RuntimeError(f"Incompatible unienv-sim client ({version}, wire {wire}); host is {__version__}, wire {WIRE_VERSION}")
        roles = frozenset(roles)
        spec = self.spec
        if not roles or not roles <= {role for role in ("physics", "render") if getattr(spec, role)}:
            raise ValueError(f"Invalid roles {roles} for {spec.name}")
        graphics = {}
        if "render" in roles:
            from ..world.graphics import configure_graphics

            caps = spec.render.capabilities
            if unknown := set(variants) - set(caps.renderers):
                raise ValueError(f"Unknown renderer variants: {sorted(unknown)}")
            active = {v: caps.for_variant(v) for v in variants}
            setup = load_symbol(spec.render.graphics_setup) if active and spec.render.graphics_setup else configure_graphics
            graphics = setup(spec.name, active, render_options or {})
        self.scene = scene = SceneSpec.from_dict(scene)
        if "physics" in roles:
            from ..world._compose import _check_world_class, _select_physics_spec

            options, _, _ = physics_options(spec, _group_physics_options(scene.physics.backends), options or {})
            spec = _select_physics_spec(spec, options)

            cls = load_symbol(spec.physics.world)
            if "render" in roles and spec.render.renderer != spec.physics.world:
                raise ValueError("Fused roles must use one implementation")
            modes = resolve_slot_modes(scene, spec.physics.capabilities, spec.name)
            _check_world_class(cls, spec, modes)
            factory = partial(cls, scene, seed=seed, options=options)
        else:
            cls = load_symbol(spec.render.standalone_renderer or spec.render.renderer)
            if not issubclass(cls, Renderer):
                raise TypeError(f"{spec.render.renderer} must implement Renderer")
            factory = cls
        self.obj = obj = factory(num_envs=num_envs, device=device)
        self.roles = roles
        requested = {}
        if variants:
            from ..world.native_options import render_groups

            requested, _ = render_groups(spec, scene.render.backends, variants)
        if "physics" in roles:
            obj.adopt(PhysicsPlan(spec.name, roles, spec.physics.capabilities, modes,
                                  eef_solver_ir=spec.physics.eef_solver_ir))
        obj.configure(replace(obj.render_plan, backend_name=spec.name, roles=roles, graphics_paths=graphics,
                              options=render_options or {}, requested_options=requested))
        self.sensor_choices = sensor_choices or {}
        self.lease = uuid4().hex
        from ..assets.export_cache import simulator_versions

        return (self.lease, getattr(obj, "world_timestep", None), getattr(obj, "world_subtimestep", None),
                getattr(obj, "render_sync_fields", None), graphics, list(simulator_versions(spec.name, extra_packages=sorted(spec.verified_with))))

    def _build(self, sample, archive, render_routes, lighting, segmentation, native_names=(), backdrop=None, skies=None, nodes=(),
               camera_faces=None):
        obj, spec = self.obj, self.spec
        if spec.prepare_assets and any("composition" in doc for doc in archive["physics"].values()):
            # Recipe loading can import native part files. Give the simulator
            # its normal asset preparation before opening those files here.
            load_symbol(spec.prepare_assets)(device=obj.device)
        physics, visual = open_assets(archive)
        sample = open_sample(sample)
        if "physics" in self.roles:
            fused = "render" in self.roles
            obj._begin_host_build()
            self.components = HostComponents(obj, spec)
            self.sensors = HostSensors(obj, self.sensor_choices, physics) if self.sensor_choices else None
            native = NativePlan(*plan_native(self.scene, spec, {spec.name: spec} if fused else {},
                                             [(spec.name, variant) for variant in lighting] if fused else ()))
            obj.adopt(replace(obj.physics_plan, native=native, physics_assets=physics, visual_assets=visual,
                              split_slots=split_slot_assets(self.scene, physics),
                              override_bindings={key: bind_overrides(h.ir, h.overrides, key) for key, h in physics.items()}))
            obj.adopt_scene_sample(sample)
        if "render" in self.roles:
            from ..scene._codec import decode
            from ..scene.spec import Background, Pose, SplatSpec

            geometry_types = {"mesh_pose": Pose, "splat": SplatSpec}
            geometry = {key: decode(value, geometry_types[key]) for key, value in (backdrop or {}).items()}
            table = open_segmentation(segmentation)
            routes = {name: frozenset(tuple(item) for item in pairs) for name, pairs in render_routes.items()}
            plans = open_lighting(lighting, self.scene.lighting, spec, num_envs=obj.batch_size,
                                  render_options=obj.render_options)
            native = None
            if "physics" not in self.roles:
                native = NativePlan(*plan_native(self.scene, None, {spec.name: spec},
                    [(spec.name, variant) for variant in lighting], names=set(native_names)))
                if set(native_names) != {item[0].name for item in native.bindings}:
                    raise ValueError("Hosted renderer native contributions differ from the frozen plan")
            for variant, background in (skies or {}).items():
                plans[variant] = replace(plans[variant], backdrop_background=decode(background, Background))
            obj.configure(replace(obj.render_plan, backdrop_geometry=geometry, segmentation=table,
                                  routes=routes, lighting=plans, native=native, camera_faces=camera_faces or {}))
        obj.build(self.scene, sample, physics, visual, self.roles)
        self.nodes = HostNodes(spec, obj, nodes, self.roles) if nodes else None
        if self.nodes is not None and self.roles == {"render"}:
            self.nodes.build_render()
        return obj.native_inputs.report if self.roles == {"render"} else None


# The allowlist binds wire names to handlers, role checks and response framing.
# Never forward a client-supplied method name to a native object.
_OPS = {
    "open": _Op(Endpoint._open, wrap_refusal=True),
    "close": _Op(Endpoint._close),
    "build": _Op(Endpoint._build, wrap_refusal=True),
    "native_options": _Op(Endpoint._native_options),
    "describe": _Op(Endpoint._describe, "physics"),
    "bind_actuator_actions": _Op(Endpoint._bind_actuator_actions, "physics", True),
    "set_named_actuator_targets": _Op(partial(_forward, "set_named_actuator_targets"), "physics", True),
    "compile": _Op(Endpoint._compile, "physics", True),
    "control_interval": _Op(Endpoint._control_interval, "physics"),
    "loaded_parity": _Op(Endpoint._loaded_parity, "physics"),
    "prepare": _Op(partial(_forward, "prepare"), "physics", True),
    "reload_envs": _Op(partial(_with_retained_sample, "reload_envs"), "physics", True),
    "validate_reset_sample": _Op(partial(_with_sample, "_validate_reset_sample"), "physics"),
    "apply_reset_sample": _Op(partial(_with_retained_sample, "apply_reset_sample"), "physics", True),
    **{op: _Op(partial(_forward, op), "physics") for op in (
        "step", "state", "write_state", "set_actuator_targets", "seed_rng", "reset_envs",
        "park_slot_choice", "bind_deformable_attachments",
    )},
    **{op: _Op(partial(_forward, op, target="components"), "physics", needs="components") for op in (
        "contact_bind", "contact_read", "body_properties_get", "body_properties_set",
    )},
    "sensor_bind": _Op(partial(_forward, "bind", target="sensors"), "physics", needs="sensors"),
    "sensor_snapshot": _Op(partial(_forward, "snapshot", target="sensors"), "physics", needs="sensors"),
    "sensor_reset": _Op(Endpoint._sensor_reset, "physics", needs="sensors"),
    "node_phase": _Op(Endpoint._node_phase, "physics", needs="nodes"),
    "node_snapshot": _Op(partial(_forward, "observations", target="nodes"), "physics", needs="nodes"),
    "render": _Op(Endpoint._render, "render"),
    "render_synced": _Op(Endpoint._render_synced, "render_only", True),
    "sync": _Op(partial(_forward, "sync"), "render"),
    "reset_render_history": _Op(partial(_forward, "reset_render_history"), "render_only"),
    "draw_debug": _Op(Endpoint._draw_debug, "render"),
    "output_metadata": _Op(partial(_forward, "output_metadata"), "render"),
    "render_parity": _Op(partial(_with_sample, "render_adapter_decisions"), "render", True),
    "update_scene": _Op(partial(_with_sample, "update_scene"), "render", True),
    "update_render_lighting": _Op(partial(_with_sample, "update_render_lighting"), "render", True),
}


def wraps_refusal(op):
    entry = _OPS.get(op)
    return entry is not None and entry.wrap_refusal
