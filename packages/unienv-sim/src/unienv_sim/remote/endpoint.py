"""Private simulator RPC adapter over UniEnv's public transformation proxy."""
from __future__ import annotations

from concurrent.futures import Future
from math import isfinite
from dataclasses import asdict
from queue import Queue
from threading import get_ident
from uuid import uuid4

from unienv_interface.transformations.transformation import DataTransformation

from .. import __version__
from ..assets.runtime_overrides import bind_overrides
from ..plugins.registry import _load
from ..scene.alternatives import SelectionError
from ..scene.spec import SceneSpec
from ..state.layout import split_slot_assets
from ..viz.api import DebugPrimitive
from ..world._native_elements import apply_native, bind_native, plan_native
from ..world.capabilities import resolve_slot_modes
from .components import HostComponents
from .documents import open_assets, open_lighting, open_sample, open_segmentation
from .sensors import HostSensors
from .nodes import HostNodes

# Do not expose generic method dispatch or native handles over the network.
_PHYSICS = frozenset({"step", "state", "write_state", "set_actuator_targets", "prepare", "compile",
                      "seed_rng", "reset_envs", "apply_reset_sample", "park_slot_choice", "reload_envs", "bind_deformable_attachments"})
_COMPONENTS = frozenset({"contact_bind", "contact_read", "body_properties_get", "body_properties_set"})
_RENDER = frozenset({"render", "sync", "update_scene", "update_render_lighting", "draw_debug", "output_metadata"})
# Includes fused control, both split-render operations and typed parity refusals.
_WIRE = 17
_PARITY_OPS = frozenset({"open", "build", "prepare", "compile", "reload_envs", "render_parity",
                         "apply_reset_sample", "update_scene", "update_render_lighting", "render_synced"})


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


class Endpoint(DataTransformation):
    has_inverse = False

    def __init__(self, spec, executor):
        self.spec, self.executor = spec, executor
        self.obj = self.lease = None
        self.roles = frozenset()
        self.sensors = self.components = self.nodes = None
        self.sensor_choices = {}

    def get_target_space_from_source(self, source_space):
        return None

    def serialize(self, source_space=None):
        raise NotImplementedError

    @classmethod
    def deserialize_from(cls, json_data, source_space=None):
        raise NotImplementedError

    def transform(self, source_space, data):
        op, args, kw = data
        if op not in _PARITY_OPS:
            return self.executor.call(self.dispatch, op, args, kw)
        try:
            return True, self.executor.call(self.dispatch, op, args, kw)
        except SelectionError as exc:
            return False, (str(exc), [item.to_metadata() for item in exc.items])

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
        self.sensors = self.components = self.nodes = None
        self.sensor_choices = {}
        if obj is not None:
            obj.close()

    def _step_interval(self, ticks, pre, post, actions, return_state):
        if pre is not None:
            if self.nodes is not None:
                self.nodes.actions(actions)
                self.nodes.phase("pre_environment_step", dt=pre)
            if self.sensors is not None:
                self.sensors.phase("pre", pre)
        elapsed = [self.obj.step() for _ in range(ticks)]
        if post is None:
            return elapsed, None, None
        if self.nodes is not None:
            self.nodes.phase("post_environment_step", dt=post)
        if self.sensors is not None:
            self.sensors.phase("post", post)
            snapshot = self.sensors.snapshot()
        else:
            snapshot = (self.obj.state(), None) if return_state else None
        return elapsed, snapshot, self.nodes.observations() if self.nodes is not None else None

    def dispatch(self, op, args, kw):
        if op == "open":
            return self._open(*args, **kw)
        if self.lease is None or not args or args[0] != self.lease:
            raise RuntimeError("This client does not own the simulator lease")
        args = args[1:]
        if op == "close":
            return self._close()
        if op == "build":
            return self._build(*args, **kw)
        if op == "compile" and "physics" in self.roles:
            pending = apply_native(self.obj)
            self.obj.compile()
            self.obj._native_objects = bind_native(self.obj, pending)
            self.obj._compiled = True
            self.obj._record_build_decisions()
            self.obj._parity.status = "built"
            return self.obj._native_report, self.obj._deformable_report(), [
                item.to_metadata() for item in self.obj._physics_adapter_decisions()]
        if self.sensors is not None and "physics" in self.roles:
            if op == "sensor_bind":
                return self.sensors.bind(*args, **kw)
            if op == "sensor_reset":
                self.sensors.reset(*args, **kw)
                return self.sensors.snapshot()
            if op == "sensor_snapshot":
                return self.sensors.snapshot()
        if self.nodes is not None and "physics" in self.roles:
            if op == "node_phase":
                stage, *rest = args
                if stage not in {"reload", "reload_stage2", "after_reload", "reset", "after_reset"} or rest:
                    raise ValueError("Invalid hosted node lifecycle phase")
                self.nodes.phase(stage, **kw)
                return self.nodes.spaces() if stage == "after_reload" else None
            if op == "node_snapshot":
                return self.nodes.observations()
        if op == "control_interval" and "physics" in self.roles:
            ticks, interval, actions, targets, return_state = args
            if type(ticks) is not int or ticks < 1 or not isfinite(interval) or interval <= 0:
                raise ValueError("Expected a positive hosted control interval and tick count")
            for target, options in targets:
                self.obj.set_actuator_targets(*target, **options)
            return self._step_interval(ticks, interval, interval, actions, return_state)
        if op == "step" and "physics" in self.roles and (self.sensors is not None or self.nodes is not None):
            pre, post, actions = args
            elapsed, snapshot, readings = self._step_interval(1, pre, post, actions, False)
            return elapsed[0], snapshot, readings
        if op == "render_synced" and self.roles == {"render"}:
            requests, render_mask, state, state_mask, lighting, cameras = args
            lighting = open_sample(lighting) if lighting is not None else None
            cameras = open_sample(cameras) if cameras is not None else None
            if lighting is not None:
                self.obj.update_render_lighting(lighting)
            if cameras is not None:
                self.obj.update_scene(cameras)
            self.obj.sync(state, mask=state_mask)
            # Share dispatch below with standalone renders and their hooks.
            op, args, kw = "render", (requests,), dict(mask=render_mask)
        if op == "sync_render" and self.roles == {"render"}:
            state, sync_mask, requests = args
            self.obj.sync(state, mask=sync_mask)
            return self.dispatch("render", (self.lease, requests), kw)
        if op == "render" and "render" in self.roles and self.nodes is not None and "physics" not in self.roles:
            self.nodes.before_render(*args, **kw)
        if op == "render_parity" and "render" in self.roles:
            sample, variants = args
            return self.obj._parity_render_decisions(open_sample(sample), variants)
        if op == "loaded_parity" and "physics" in self.roles:
            from ..assets._loaded_model import contact_evidence, link_poses, neutralize_unprobed_drives, snapshot

            if len(args) != 2 or kw or not isinstance(args[0], str) or args[1] not in ("model", "poses", "contacts", "neutral_drives"):
                raise ValueError("loaded_parity needs a bound entity and a supported observation")
            return {"model": snapshot, "poses": link_poses, "contacts": contact_evidence,
                    "neutral_drives": neutralize_unprobed_drives}[args[1]](self.obj, args[0])
        if op == "native_options":
            return getattr(self.obj, "_native_effective", {})
        if self.components is not None and op in _COMPONENTS:
            return getattr(self.components, op)(*args, **kw)
        if op == "describe" and "physics" in self.roles:
            return (self.obj.state_space, {key: asdict(value) for key, value in self.obj.index.items()},
                    self.obj._built_asset_scales, self.obj.build_report())
        if op not in ((_PHYSICS if "physics" in self.roles else frozenset()) |
                      (_RENDER if "render" in self.roles else frozenset())):
            raise ValueError(f"Operation {op!r} is not supported by hosted roles {sorted(self.roles)}")
        if op in ("reload_envs", "apply_reset_sample"):
            sample, retained, *rest = args
            self.obj._scene_values = open_sample(retained).values
            args = (open_sample(sample), *rest)
        if op in ("update_scene", "update_render_lighting"):
            args = (open_sample(args[0]), *args[1:])
        if op == "draw_debug":
            args = (tuple(DebugPrimitive(**{**d, "batched": frozenset(d["batched"])}) for d in args[0]), *args[1:])
        return getattr(self.obj, op)(*args, **kw)

    def _open(self, wire, version, roles, scene, num_envs, device, seed, options, render_options=None, variants=(), sensor_choices=None):
        from functools import partial

        from ..world.renderer import Renderer

        if self.lease is not None:
            raise RuntimeError("Host already owns a simulator; use a separate host for another world")
        if wire != _WIRE or version != __version__:
            raise RuntimeError(f"Incompatible unienv-sim client ({version}, wire {wire}); host is {__version__}, wire {_WIRE}")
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
            active = {v: caps.variants.get(v, caps) for v in variants}
            setup = _load(spec.render.graphics_setup) if active and spec.render.graphics_setup else configure_graphics
            graphics = setup(spec.name, active, render_options or {})
        self.scene = scene = SceneSpec.from_dict(scene)
        if "physics" in roles:
            cls = _load(spec.physics.world)
            if "render" in roles and spec.render.renderer != spec.physics.world:
                raise ValueError("Fused roles must use one implementation")
            from ..world.make import _check_world_class

            modes = resolve_slot_modes(scene, spec.physics.capabilities, spec.name)
            _check_world_class(cls, spec, modes)
            factory = partial(cls, scene, seed=seed, options=options)
        else:
            cls = _load(spec.render.standalone_renderer or spec.render.renderer)
            if not issubclass(cls, Renderer):
                raise TypeError(f"{spec.render.renderer} must implement Renderer")
            factory = cls
        self.obj = obj = factory(num_envs=num_envs, device=device)
        self.roles = obj.roles = roles
        obj.graphics_paths, obj.render_options = graphics, render_options or {}
        if variants:
            from ..world.native_options import render_groups

            obj._requested_render_options, _ = render_groups(spec, scene.render.backends, variants)
        if "physics" in roles:
            obj.backend_name, obj.capabilities = spec.name, spec.physics.capabilities
            obj.slot_modes = obj.sampler.slot_modes = modes
        self.sensor_choices = sensor_choices or {}
        self.lease = uuid4().hex
        from ..assets._cache import simulator_versions

        return (self.lease, getattr(obj, "world_timestep", None), getattr(obj, "world_subtimestep", None),
                getattr(obj, "_remote_sync_fields", None), graphics, list(simulator_versions(spec.name, extra_packages=sorted(spec.verified_with))))

    def _build(self, sample, archive, render_routes, lighting, segmentation, native_names=(), backdrop=None, skies=None, nodes=()):
        obj, spec = self.obj, self.spec
        physics, visual = open_assets(archive)
        sample = open_sample(sample)
        if "physics" in self.roles:
            fused = "render" in self.roles
            obj._parity.begin()
            obj._native_objects = {}
            obj._compiled = False
            self.components = HostComponents(obj, spec)
            self.sensors = HostSensors(obj, self.sensor_choices, physics) if self.sensor_choices else None
            obj._native_plan, obj._native_report = plan_native(
                self.scene, spec, {spec.name: spec} if fused else {},
                [(spec.name, variant) for variant in lighting] if fused else (),
            )
            obj.physics_assets, obj.visual_assets = physics, visual
            obj._configure_slot_layouts(split_slot_assets(self.scene, physics))
            obj._override_plans = {key: bind_overrides(h.ir, h.overrides, key) for key, h in physics.items()}
            obj._scene_values = sample.values
        if "render" in self.roles:
            from dataclasses import replace
            from ..scene._codec import decode
            from ..scene.spec import Background, Pose, SplatSpec

            geometry_types = {"mesh_pose": Pose, "splat": SplatSpec}
            obj._backdrop_geometry = {key: decode(value, geometry_types[key]) for key, value in (backdrop or {}).items()}
            obj.segmentation = open_segmentation(segmentation)
            obj._render_routes = {name: frozenset(tuple(item) for item in pairs) for name, pairs in render_routes.items()}
            obj._lighting_plans = open_lighting(lighting, self.scene.lighting, spec, num_envs=obj.batch_size)
            if "physics" not in self.roles:
                obj.backend_name = spec.name
                obj._native_plan, obj._native_report = plan_native(self.scene, None, {spec.name: spec},
                    [(spec.name, variant) for variant in lighting], names=set(native_names))
                if set(native_names) != {item[0].name for item in obj._native_plan}:
                    raise ValueError("Hosted renderer native contributions differ from the frozen plan")
            for variant, background in (skies or {}).items():
                plan = obj._lighting_plans[variant]
                obj._lighting_plans[variant] = replace(plan, backdrop_background=decode(background, Background))
        obj.build(self.scene, sample, physics, visual, self.roles)
        self.nodes = HostNodes(spec, obj, nodes, self.roles) if nodes else None
        if self.nodes is not None and self.roles == {"render"}:
            self.nodes.build_render()
        return getattr(obj, "_native_report", {}) if self.roles == {"render"} else None
