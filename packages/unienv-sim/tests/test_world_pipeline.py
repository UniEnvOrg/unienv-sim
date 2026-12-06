from dataclasses import replace

import numpy as np
import pytest
from unienv_interface.space import DictSpace

from unienv_sim import CameraSpec, Intrinsics, SceneSpec
from unienv_sim.world import PhysicsCapabilities, RenderCapabilities, RenderPipeline, SimWorld


class EmptyWorld(SimWorld):
    capabilities = PhysicsCapabilities(devices=("cpu",), masked_reload=True)

    def __init__(self, scene, mode="none"):
        self.capabilities = replace(self.capabilities, seeding=mode)
        super().__init__(scene, num_envs=3, seed=7)
        self.events = []
        self.state_space = DictSpace(self.backend, {})

    def seed_rng(self, seeds, mask=None):
        self.events.append((seeds, mask))

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self.events.append("build")

    def prepare(self, mask=None):
        self.events.append("prepare")

    def compile(self):
        self.events.append("compile")

    def reload_envs(self, sample, mask):
        self.events.append("reload_envs")

    def reset_envs(self, mask=None):
        self.events.append("reset_envs")

    def step(self):
        return self.world_timestep

    @property
    def state_space(self):
        return self._state_space

    @state_space.setter
    def state_space(self, space):
        self._state_space = space

    index = {}
    native = None

    def state(self, mask=None):
        return {}

    def write_state(self, fields, mask=None):
        assert fields == {}

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        raise AssertionError("no actuators")


@pytest.mark.parametrize("mode", ["none", "global", "per_env"])
def test_native_seeding_only_at_declared_granularity(mode):
    world = EmptyWorld(SceneSpec(.1), mode)
    world.reload()
    world.reload_stage2()
    world.after_reload()
    mask = np.array([True, False, True])
    world.reset(mask=mask)
    world.reset(seed=33, mask=mask)
    world.reload(seed=45, mask=mask)
    world.reload_stage2(mask=mask)
    world.after_reload(mask=mask)
    assert [x for x in world.events if isinstance(x, str)] == [
        "build", "prepare", "compile", "reset_envs", "reset_envs", "reload_envs", "prepare",
    ]
    calls = [x for x in world.events if isinstance(x, tuple)]
    if mode == "none":
        assert not calls
    elif mode == "global":
        assert calls == [(world.sampler.global_seed, None)]
    else:
        assert len(calls) == 3
        assert calls[0][0].shape == (3,) and calls[0][1] is None
        np.testing.assert_array_equal(calls[-1][0], world.sampler.env_seeds([0, 2]))
        assert all(rows is mask for _, rows in calls[1:])
        assert calls[0][0][1] == world.sampler.env_seed(1)


class Recorder:
    capabilities = RenderCapabilities(renderers=("near", "far"), devices=("cpu",))

    def __init__(self):
        self.calls = []
        self.syncs = []

    def sync(self, state, mask=None):
        self.syncs.append(mask)

    def render(self, requests, mask=None):
        self.calls.append(requests)
        n = int(mask.sum()) if mask is not None else 3
        return {name: {key: np.zeros((n, 4, 6, 3), np.uint8) if key == "rgb" else
                             np.zeros((n, 4, 6), np.float32) for key in keys}
                for name, keys in requests.items()}


def test_render_requests_group_by_backend_and_select_renderer_per_output():
    scene = SceneSpec(.1, cameras=[
        CameraSpec("front", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"rgb": "first.far", "depth": "second.near"}),
        CameraSpec("side", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"depth": "first.near"}),
    ])
    world = EmptyWorld(scene)
    first, second = Recorder(), Recorder()
    pipeline = RenderPipeline(world, {"first": first, "second": second}, render_mask=np.array([True, False, True]))
    result = pipeline.render(["front", "side"])
    assert first.calls == [{"front": {"rgb": "far"}, "side": {"depth": "near"}}]
    assert second.calls == [{"front": {"depth": "near"}}]
    assert len(first.syncs) == len(second.syncs) == 1
    assert result["front"]["rgb"].shape == (2, 4, 6, 3)
    assert pipeline.output_metadata("front", "depth") == {"renderer": "second.near", "render_env_ids": [0, 2]}
