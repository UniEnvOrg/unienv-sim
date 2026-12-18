import pytest

from unienv_sim import make_world
from unienv_sim.conformance.scenes import arm_scene, initialize
from unienv_sim.errors import UnsupportedError


def test_native_binding_exposes_local_model_and_canonical_index():
    pytest.importorskip('mujoco', reason='arm_scene uses an MJCF fixture')
    scene = arm_scene()
    name = scene.robots[0].name
    world = make_world(scene, physics='reference', num_envs=2)
    try:
        with pytest.raises(UnsupportedError, match="no compiled local native binding"):
            world.native_binding(name)
        world.freeze_scene()
        with pytest.raises(UnsupportedError, match='no compiled local native binding'):
            world.native_binding(name)
        initialize(world)
        for row in (0, 1):
            binding = world.native_binding(name, row)
            assert binding.model is world.native
            assert binding.index is world.index[name]
        for row in (-1, 2, 0.5):
            with pytest.raises(ValueError, match='Invalid environment row'):
                world.native_binding(name, row)
        with pytest.raises(UnsupportedError) as unknown:
            world.native_binding('unknown')
        assert unknown.value.items[0].rule_id == 'world.native.binding'
    finally:
        world.close()


@pytest.mark.hosting
def test_native_binding_never_exposes_a_host_model():
    from unienv_sim import HostConfig

    scene = arm_scene()
    world = make_world(scene, physics='reference', physics_host=HostConfig())
    try:
        initialize(world)
        for name in (scene.robots[0].name, 'unknown'):
            with pytest.raises(UnsupportedError) as unavailable:
                world.native_binding(name)
            assert unavailable.value.items[0].rule_id == 'world.native.binding'
    finally:
        world.close()


@pytest.mark.parametrize('backend', ['reference', 'mujoco'])
def test_mujoco_sidecar_requires_newton_or_mjwarp(backend):
    if backend == "mujoco":
        pytest.importorskip("unienv_sim_mujoco")
    pytest.importorskip('mujoco', reason='arm_scene uses an MJCF fixture')
    world = make_world(arm_scene(), physics=backend, render=False)
    try:
        assert not world.capabilities.mujoco_sidecar
        with pytest.raises(UnsupportedError, match='compiled local Newton'):
            world.mujoco_sidecar()
        initialize(world)
        with pytest.raises(UnsupportedError, match='compiled local Newton') as unavailable:
            world.mujoco_sidecar()
        assert unavailable.value.items[0].rule_id == 'world.mujoco_sidecar'
    finally:
        world.close()
