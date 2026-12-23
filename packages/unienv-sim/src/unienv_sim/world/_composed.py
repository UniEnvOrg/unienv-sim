"""Stable proxy for applying scene contributions before constructing a backend."""
from ..scene.contributions import SceneContributions, SceneOpenError
from ..viz.api import Viz
from .build_report import BuildReport
from .index import NativeBinding, _native_binding_row, _native_binding_unavailable
from .sim_world import SimWorld


class _ComposedWorld:
    """Stable world identity while the scene is open; dispatch once to the selected plugin at freeze."""

    def __init__(self, scene, spec, num_envs, device, compose, hosted_physics, default_renderer=None, *,
                 options=None, debug=False):
        # Names private to the proxy must not shadow plugin fields (e.g. Genesis
        # also has `_scene`, and MuJoCo has `_spec`). After freeze, components
        # write and read the same backend fields whether using the proxy or the
        # concrete world supplied to a native handler.
        self._composed_scene = SceneContributions(scene)
        self._composed_hosted = hosted_physics
        self._composed_spec, self._composed_build, self._composed_world = spec, compose, None
        self._composed_nenv, self._composed_device = num_envs, device
        self._composed_viz = Viz(num_envs)
        self._composed_sensor_choices = {}
        self._composed_scene_checks = []
        self._composed_bindings = []
        self._composed_sensor_nodes = {}
        self._composed_report = BuildReport()
        self._composed_default_renderer = default_renderer
        self._composed_options = options
        self._composed_debug = debug

    @property
    def debug(self) -> bool:
        return self._composed_debug

    @property
    def hosted_physics(self):
        if self._composed_world is None:
            return self._composed_hosted
        return getattr(self._composed_world, "hosted_physics", False)

    @property
    def __class__(self):
        world = self._composed_world
        return type(world) if world is not None else SimWorld

    @property
    def scene(self):
        return self._composed_scene

    @property
    def backend_name(self):
        return self._composed_spec.name

    @property
    def capabilities(self):
        world = self._composed_world
        if world is not None:
            return world.capabilities
        spec = self._composed_spec
        if spec.physics.select_capabilities is not None:
            from ._compose import _select_scene_physics_spec

            spec = _select_scene_physics_spec(spec, self.scene.physics, self._composed_options or {})
        return spec.physics.capabilities

    @property
    def batch_size(self):
        return self._composed_nenv

    @property
    def device(self):
        world = self._composed_world
        return self._composed_device if world is None else world.device

    @property
    def viz(self):
        return self._composed_viz

    @property
    def scene_frozen(self):
        return self.scene.frozen

    def _composed_backends(self):
        names = [self.backend_name, (self._composed_default_renderer or "").partition(".")[0]]
        names.extend(route.partition(".")[0] for camera in self.scene.cameras for route in camera.outputs.values()
                     if route and route != "overlay")
        return tuple(dict.fromkeys(name for name in names if name))

    def bind_on_freeze(self, callback):
        """Give a declaration the concrete backend once the authored scene is frozen."""
        if self._composed_world is None:
            self._composed_bindings.append(callback)
        else:
            callback(self._composed_world)

    def _set_fallback_policy(self, policy):
        self._composed_scene._set_fallback_policy(policy)

    def freeze_scene(self):
        if self._composed_world is None:
            ledger = self._composed_report
            ledger.begin()
            world = None
            try:
                world = self._composed_build(self.scene.snapshot(), self._composed_scene_checks,
                                             self._composed_sensor_choices, self._composed_sensor_nodes, ledger)
                world._world_debug = self.debug
                world._adopt_ledger(ledger)
                for bind in self._composed_bindings:
                    bind(world)
            except Exception as exc:
                if world is not None:
                    world.close()
                ledger.fail("freeze", exc)
                exc.build_report = self.build_report()
                raise
            ledger.status = "frozen"
            world._adopt_client_inputs(self.viz, self._composed_sensor_choices)
            self.scene._freeze(world.scene)
            self._composed_world = world
            self._composed_build = None
            self._composed_scene_checks.clear()
            self._composed_bindings.clear()

    def build_report(self):
        if self._composed_world is None:
            return self._composed_report.snapshot(debug=self.debug)
        return self._composed_world.build_report()

    def _build_stage(self, stage, kwargs):
        try:
            return getattr(self._composed_world, stage)(**kwargs)
        except Exception as exc:
            ledger = self._composed_report
            ledger.fail(stage, exc)
            exc.build_report = self.build_report()
            raise

    def reload(self, **kwargs):
        self.freeze_scene()
        return self._build_stage("reload", kwargs)

    def reload_stage2(self, **kwargs):
        return self._build_stage("reload_stage2", kwargs)

    def after_reload(self, **kwargs):
        return self._build_stage("after_reload", kwargs)

    def close(self):
        if self._composed_world is not None:
            return self._composed_world.close()

    def mujoco_sidecar(self):
        if self._composed_world is None:
            return SimWorld.mujoco_sidecar(self)
        return self._composed_world.mujoco_sidecar()

    def native_binding(self, entity: str, env_id: int = 0) -> NativeBinding:
        world = self._composed_world
        if world is None:
            _native_binding_row(env_id, self.batch_size)
            raise _native_binding_unavailable(self.backend_name, entity)
        return world.native_binding(entity, env_id)

    def _native_state_world(self):
        from ..errors import unsupported
        from .build_report import WORLD_RULES

        if self._composed_world is None:
            raise unsupported(WORLD_RULES, "world.native.state", "physics/native_state",
                              f"{self.backend_name}: compile the world before requesting native state",
                              consumer=self.backend_name, role="physics")
        return self._composed_world

    @property
    def native_state_space(self):
        return self._native_state_world().native_state_space

    def native_state(self, mask=None):
        return self._native_state_world().native_state(mask)

    def write_native_state(self, native, mask=None):
        return self._native_state_world().write_native_state(native, mask)

    @property
    def sensor_selections(self):
        """Declarations collected before the native world is bound."""
        world = self._composed_world
        return world.sensor_selections if world is not None else self._composed_sensor_choices

    def __getattr__(self, name):
        if name.startswith(("__", "_composed_")):
            raise AttributeError(name)
        world = self._composed_world
        if world is not None:
            return getattr(world, name)
        if name == "_sensor_choices":
            return self._composed_sensor_choices
        if name == "_scene_checks":
            return self._composed_scene_checks
        raise SceneOpenError(f"Cannot read world.{name}: the scene is still open; "
                             "spaces and runtime properties depend on the complete scene. "
                             "Call freeze_scene() or make_env() first.")

    def __setattr__(self, name, value):
        if name.startswith("_composed_"):
            object.__setattr__(self, name, value)
        elif self._composed_world is None or isinstance(getattr(type(self), name, None), property):
            raise AttributeError(f"Cannot assign world.{name}; use the scene contribution methods for structural edits")
        else:
            setattr(self._composed_world, name, value)

    def __delattr__(self, name):
        if name.startswith("_composed_") or self._composed_world is None:
            object.__delattr__(self, name)
        else:
            delattr(self._composed_world, name)
