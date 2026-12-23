"""Managed free-body park slots share the same state as Lab's asset views."""

import numpy as np
import pytest


@pytest.mark.gpu
@pytest.mark.newton
def test_park_slot_link_velocity(isaac_world, isaac_backend):
    from unienv_sim import Asset, ObjectSlot, ObjectSpec, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.state.layout import slot_asset_key

    def choice(i):
        mass = Inertial(.2, com=(.01, -.004, .002 * i), inertia=(.001, .001, .001, 0., 0., 0.))
        link = Link("root", mass, collisions=(CollisionGeom("item", Box((.05, .06, .07))),))
        name = f"item{i}"
        return ObjectSpec(name, Asset(AssetIR(name, "root", (link,))))

    slot = ObjectSlot("item", [choice(i) for i in range(4)], mode="park", allow_empty=True)
    world = initialize(isaac_world(SceneSpec(.002, slots=[slot]), physics=isaac_backend, render=False, num_envs=4))
    assert "item" in world._rigid_slots
    pose = [[0., 0., .2, .5, .5, .5, .5]] * 4
    spin = [[.125, .25, -.5, .5, -1., 2.]] * 4
    world.write_state({"item": {"root_pose": pose, "root_twist": spin, "choice": [0, 3, -1, 2]}})
    state = world.state()["item"]
    np.testing.assert_allclose(host(state["root_twist"]), [*spin[:2], [0.] * 6, spin[3]], atol=1e-7)
    np.testing.assert_array_equal(host(state["root_pose"])[2], [0., 0., 0., 1., 0., 0., 0.])
    world.step()
    # The live joint coordinates back the Lab views even before FK runs.
    world.write_state({"item": {"choice": [1, 0]}}, mask=[False, True, True, False])
    held = world.state()["item"]
    checkpoint = world.native_state()
    world.step()
    world.write_native_state(checkpoint)
    for key, value in world.state()["item"].items():
        np.testing.assert_array_equal(host(value), host(held[key]))
    # Multiple writes before a read must invalidate Lab caches on both rows.
    for mask in ([False, True, False, False], [False, False, True, False]):
        world.write_state({"item": {"root_twist": spin[:1]}}, mask=mask)
    # Exposing assets opts out of grouping. Compare independent packing on
    # the very same tick, without a solver step masking stale native caches.
    assets = world.native_assets
    for row, variant in ((1, "item1"), (2, "item0")):
        data = assets[slot_asset_key("item", variant)].data
        np.testing.assert_allclose(host(data.root_link_vel_w.torch[row]), spin[0], atol=1e-7)
        assert not host(data.body_com_acc_w.torch[row]).any()
    world.write_native_state(checkpoint)
    actual = world.state()["item"]
    for key in held:
        np.testing.assert_array_equal(host(actual[key]), host(held[key]))


@pytest.mark.gpu
@pytest.mark.newton
def test_park_slot_group_after_split(isaac_world, isaac_backend):
    from unienv_sim import ObjectSlot, ObjectSpec, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    split = ObjectSlot("tools", [ObjectSpec("cube", box), ObjectSpec("arm", asset("arm.xml"))], mode="park")
    shared = ObjectSlot("parts", [ObjectSpec(f"part{i}", box) for i in range(3)], mode="park")
    scene = SceneSpec(.002, slots=[split, shared])
    world = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=3))
    assert set(world._rigid_slots) == {"parts"}
    world.write_state({"tools": {"choice": [0, 1, 0]}})
    before = world.state()["tools"]
    poses = [[0., 0., z, 1., 0., 0., 0.] for z in (2., 3., 4.)]
    world.write_state({"parts": {"choice": [2, 0, 1], "root_pose": poses}})
    state = world.state()
    np.testing.assert_array_equal(host(state["parts"]["root_pose"]), poses)
    for key in before:
        np.testing.assert_array_equal(host(state["tools"][key]), host(before[key]))
