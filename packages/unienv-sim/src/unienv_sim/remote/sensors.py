"""Sensor node lifecycle split between the composer and a physics host.

The client constructs the selected class so its scene contributions are identical
in both modes. Only the simulator host binds or samples it. The wire accepts
sensor kinds and installed provider names, never callable or module names.
"""

def attach_hosted_node(node):
    world = node.world

    def bind(*, priority=0, mask=None):
        node.observation_space = world._host_sensor_spaces[node.name]

    def read():
        return world._host_sensor_readings()[node.name]

    def noop(*args, **kwargs):
        pass

    node.after_reload, node.get_observation = bind, read
    node.after_reset = node.pre_environment_step = node.post_environment_step = noop


class HostSensors:
    """Reconstruct nodes from validated configuration on every full build."""

    def __init__(self, world, requested, assets):
        from ..nodes.sensors import _sensor_factory
        from ..scene.contributions import SceneContributions

        class Construction:
            backend_name = world.backend_name
            capabilities = world.capabilities
            batch_size = world.batch_size
            device = world.device
            scene_frozen = False

            @property
            def sensor_selections(self):
                return self._sensor_choices

        scope = Construction()
        scope.scene = SceneContributions(world.scene)
        scope._sensor_choices, scope._scene_checks = {}, []
        self.world, self.nodes = world, {}
        for name, record in requested.items():
            factory, config = _sensor_factory(record)
            node = factory(scope, name, impl=record["provider"], **config)
            if node.computed != record["computed"]:
                raise ValueError(f"Sensor {name!r}: installed host provider does not match {record['computed']!r}")
            node.validate_sensor_scene(world.scene, assets)
            self.nodes[name] = node
        # Only the frozen scene can describe native elements. This also detects
        # providers that disagree about the channels for a given configuration.
        if tuple(scope.scene.native_elements) != tuple(world.scene.native_elements):
            raise ValueError("Hosted sensor declarations differ from the frozen scene's native elements")
        world._sensor_choices = scope._sensor_choices
        for node in self.nodes.values():
            node.world = world

    def bind(self, mask=None):
        for node in self.nodes.values():
            node.after_reload(mask=mask)
        return {name: node.observation_space for name, node in self.nodes.items()}

    def reset(self, mask=None):
        mask = None if mask is None else self.world.backend.asarray(mask, device=self.world.device)
        for node in self.nodes.values():
            for priority in sorted(node.after_reset_priorities, reverse=True):
                node.after_reset(priority=priority, mask=mask)

    def phase(self, stage, dt):
        callbacks = [(p, node) for node in self.nodes.values()
                     for p in getattr(node, f"{stage}_environment_step_priorities")]
        for priority, node in sorted(callbacks, key=lambda item: item[0], reverse=True):
            getattr(node, f"{stage}_environment_step")(dt, priority=priority)

    def snapshot(self):
        return self.world.state(), {name: node.get_observation() for name, node in self.nodes.items()}
