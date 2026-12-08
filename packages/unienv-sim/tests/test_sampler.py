from statistics import median
from time import perf_counter

import numpy as np
import pytest

from unienv_sim import Choice, Fixed, Normal, ObjectSlot, ObjectSpec, RobotSpec, SceneSampler, SceneSpec, Uniform, make_world
from unienv_sim.assets import AssetOverrides, LinkOverride, MaterialOverride


def _robot_scene(order=("mean", "uniform")):
    values = {"mean": Normal((0., 1.), .1, low=-.15), "uniform": Uniform(-1, 1)}
    return SceneSpec(.1, robots=[RobotSpec("arm", "arm.urdf",
                                           initial_joint_positions={k: values[k] for k in order})])


def test_counter_draws_depend_on_env_episode_and_path():
    full = SceneSampler(_robot_scene(), 4, 71)
    split = SceneSampler(_robot_scene(("uniform", "mean")), 4, 71)
    only = np.array([False, True, False, True])
    assert [split.env_seed(i) for i in range(4)] == [full.env_seed(i) for i in range(4)]
    assert len(set(full.env_seeds(np.arange(4)))) == 4
    for _ in range(4):
        expected = full.sample("reset").values["arm"]["initial_joint_positions"]
        got = split.sample("reset", only).values["arm"]["initial_joint_positions"]
        other = split.sample("reset", ~only).values["arm"]["initial_joint_positions"]
        for key in got:
            np.testing.assert_array_equal(got[key], expected[key][only])
            np.testing.assert_array_equal(other[key], expected[key][~only])
    assert not np.array_equal(full.sample("reset").values["arm"]["initial_joint_positions"]["uniform"], expected["uniform"])
    assert full.sample("reset", [False] * 4).values == {}
    with pytest.raises(ValueError, match="boolean"):
        full.sample("reset", [0, 1, 0, 1])


def test_sampling_phases_nested_overrides_and_slot_modes():
    scene = SceneSpec(.1, objects=[ObjectSpec("build", "x", resample_on="build"),
                                   ObjectSpec("reload", "y", resample_on="reload")],
                      robots=[RobotSpec("reset", "x", overrides=AssetOverrides(links={
                          "re:finger.*": LinkOverride(mass=Uniform(1, 2), friction=.3, material=MaterialOverride(
                              base_color_texture=Choice(["short", "longer_name"], [0, 1])))
                      }))], slots=[ObjectSlot("park", [ObjectSpec("one", "x"), ObjectSpec("two", "y")], p=[1, 0]),
                                  ObjectSlot("batch", [ObjectSpec("one", "x"), ObjectSpec("two", "y")], mode="reload")])
    sampler = SceneSampler(scene, 8, 2)
    build = sampler.sample("build").values
    assert set(build) == {"build", "reload", "reset", "park", "batch", "_lighting"}
    assert len(set(build["batch"]["choice"])) == 1
    reload = sampler.sample("reload").values
    assert set(reload) == {"reload", "reset", "park", "batch", "_lighting"}
    assert len(set(reload["batch"]["choice"])) == 1
    assert "choice" not in sampler.sample("reload", [True] + [False] * 7).values["batch"]
    reset = sampler.sample("reset").values
    assert set(reset) == {"reset", "park", "batch"}
    assert "choice" not in reset["batch"]
    np.testing.assert_array_equal(reset["park"]["choice"], np.zeros(8))
    finger = reset["reset"]["overrides"]["links"]["re:finger.*"]
    assert np.all((finger["mass"] >= 1) & (finger["mass"] <= 2)) and "friction" not in finger
    assert finger["material"]["base_color_texture"].tolist() == ["longer_name"] * 8


def test_public_draws_are_packed_stable_and_scoped():
    sampler = SceneSampler(SceneSpec(.1), 1, 42)
    selected = sampler.uniform("clutter/locations", (4, 3))
    assert selected.shape == (1, 4, 3) and np.all((0 <= selected) & (selected < 1))
    np.testing.assert_array_equal(sampler.draw(Uniform(np.zeros((4, 3)), 1), "clutter/locations"), selected)
    np.testing.assert_array_equal(sampler.uniform("clutter/locations", (4, 3), [True]), selected)
    assert not np.array_equal(sampler.uniform("clutter/sizes", (4, 3)), selected)
    assert not np.array_equal(sampler.uniform("clutter/locations", (4, 3), phase="build"), selected)
    assert sampler.draw(Choice(["first", "second"], [0, 1]), "material").tolist() == ["second"]
    np.testing.assert_array_equal(sampler.draw(Fixed([1, 2]), "offsets"), [[1, 2]])
    assert sampler.uniform("clutter/locations", (4, 3), [False]).shape == (0, 4, 3)
    assert sampler.uniform("empty-axis", (0, 2)).shape == (1, 0, 2)


def test_public_draws_agree_between_worlds_and_keep_other_envs_current():
    pytest.importorskip("mujoco")
    from contextlib import ExitStack

    from unienv_sim.conformance.scenes import initialize

    def draw(world, mask=None):
        return world.sampler.draw(Normal((0., 1.), .1), "task/goal", mask)

    with ExitStack() as stack:
        reference, mujoco = worlds = [make_world(SceneSpec(.01), physics=backend, num_envs=3, seed=71)
                                       for backend in ("reference", "mujoco")]
        for world in worlds:
            stack.callback(world.close)
            initialize(world)
            world.reset()
        first = draw(reference)
        np.testing.assert_array_equal(first, draw(mujoco))
        mujoco.reset(mask=[False, False, True])
        np.testing.assert_array_equal(draw(mujoco, [True, True, False]), first[:2])
        assert not np.array_equal(draw(mujoco, [False, False, True]), first[2:])
        reference.reset(mask=[False, False, True])
        np.testing.assert_array_equal(draw(mujoco), draw(reference))
        reference.reset(mask=[True, False, False])
        mujoco.reset(mask=[True, False, False])
        np.testing.assert_array_equal(draw(mujoco), draw(reference))
        assert not np.array_equal(draw(mujoco)[0], first[0])


def test_reset_has_no_per_env_generator_cost():
    dists = {str(i): Uniform(-1, 1) if i % 2 else Normal(0, 1) for i in range(20)}
    sampler = SceneSampler(SceneSpec(.1, robots=[RobotSpec("arm", "x", initial_joint_positions=dists)]), 4096, 9)
    sampler.sample("build")
    timings = []
    for _ in range(9):
        start = perf_counter()
        sampler.sample("reset")
        timings.append(perf_counter() - start)
    # A generous CI guard against a Python/env loop, not a machine-specific latency SLA.
    assert median(timings) < .050, f"median reset took {median(timings) * 1000:.2f} ms"
