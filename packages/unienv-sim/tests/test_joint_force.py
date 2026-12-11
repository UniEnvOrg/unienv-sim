"""Portable contracts for solver joint-force readings."""
from types import SimpleNamespace

import pytest

from unienv_sim import SceneSpec
from unienv_sim.errors import UnsupportedError
from unienv_sim.nodes import JointForceNode, sensor_from_config
from unienv_sim.plugins import PhysicsCapabilities


def test_joint_force_quantity_refusal_and_node_config_roundtrip():
    world = SimpleNamespace(backend_name="fake", capabilities=PhysicsCapabilities(), scene_frozen=False)
    with pytest.raises(UnsupportedError, match="does not expose 'smooth'"):
        JointForceNode(world, "load", entity="arm")
    with pytest.raises(ValueError, match="Unknown joint force quantity"):
        JointForceNode(world, "load", entity="arm", quantity="unphysical")
    world.capabilities = PhysicsCapabilities(derived_sensors=frozenset({"JointForce"}),
                                             joint_force_quantities=frozenset({"constraint"}))
    world.scene = SceneSpec(.02)
    world._sensor_choices, world._scene_checks = {}, []
    JointForceNode(world, "load", entity="arm", joints="elbow", quantity="constraint")
    row = world._sensor_choices.pop("load")
    restored = sensor_from_config(world, "load", row)
    assert (restored.entity, restored.joints, restored.quantity) == ("arm", ("elbow",), "constraint")
    assert world._sensor_choices["load"] == row
