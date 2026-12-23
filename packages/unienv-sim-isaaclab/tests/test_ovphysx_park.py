"""DirectGPU slot switches keep gravity overrides private and the Lab views current."""

import numpy as np
import pytest


@pytest.mark.gpu
@pytest.mark.physx
def test_masked_park_gravity_and_native_handoff(isaac_world, isaac_backend):
    from unienv_sim import Asset, ObjectSlot, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link
    from unienv_sim.conformance.scenes import host, initialize

    mass = Inertial(.2, com=(.01, -.004, .002), inertia=(.001, .001, .001, 0., 0., 0.))
    link = Link("root", mass, collisions=(CollisionGeom("item", Box((.05, .06, .07))),))
    box = Asset(AssetIR("item", "root", (link,)))
    slot = ObjectSlot("pieces", [ObjectSpec("falls", box), ObjectSpec("floats", box, disable_gravity=True)],
                      mode="park", allow_empty=True, pose=Pose((0., 0., 1.)))
    dt = .002
    world = initialize(isaac_world(SceneSpec(dt, slots=[slot]), physics=isaac_backend, render=False, num_envs=3))
    assert "pieces" in world._rigid_slots
    world.write_state({"pieces": {"choice": [0, 1, -1]}})
    snapshot = {k: v.clone() for k, v in world.state()["pieces"].items()}
    for _ in range(10):
        world.step()
    np.testing.assert_allclose(host(world.state()["pieces"]["root_twist"])[:, 2], [-9.81 * 10 * dt, 0., 0.], atol=1e-6)
    world.reset(mask=[True, False, True])
    world.write_state({"pieces": {"choice": [-1, -1, -1]}})
    world.step()
    world.write_state({"pieces": snapshot})
    world.step()
    np.testing.assert_allclose(host(world.state()["pieces"]["root_twist"])[:, 2], [-9.81 * dt, 0., 0.], atol=1e-6)

    # Masked thaw, then two separate edits in the same tick. The raw Lab views
    # must see both, including the conversion from link to COM velocity.
    spin = [.125, .25, -.5, .5, -1., 2.]
    world.write_state({"pieces": {"choice": [1, 0]}}, mask=[True, True, False])
    for mask in ([True, False, False], [False, True, False]):
        world.write_state({"pieces": {"root_pose": [[0., 0., .2, .5, .5, .5, .5]], "root_twist": [spin]}}, mask=mask)
    np.testing.assert_allclose(host(world.state()["pieces"]["root_twist"]), [spin, spin, [0.] * 6], atol=1e-7)
    assets = world.native_assets
    for row, name in enumerate(("floats", "falls")):
        native = assets[f"pieces/{name}"]
        flags = np.empty(3, dtype=np.uint8)
        native.root_view.binding_for("rigid_body_disable_gravity").read(flags)
        np.testing.assert_array_equal(flags, int(name == "floats"))
        np.testing.assert_allclose(host(native.data.root_link_vel_w.torch[row]), spin, atol=1e-7)
        assert not host(native.data.body_com_acc_w.torch[row]).any()
    world.step()
    assert not world._rigid_slots
    assert not host(assets["pieces/falls"].data.root_link_vel_w.torch[0]).any()


@pytest.mark.gpu
@pytest.mark.physx
def test_debug_reset_checks_parked_poses(isaac_world, isaac_backend, monkeypatch):
    import warp as wp
    from unienv_sim import ObjectSlot, ObjectSpec, SceneSpec
    from unienv_sim.conformance.scenes import asset, initialize

    monkeypatch.setenv("UNIENV_SIM_DEBUG", "1")
    box = asset("box.urdf")
    slot = ObjectSlot("pieces", [ObjectSpec("a", box), ObjectSpec("b", box)], mode="park")
    world = initialize(isaac_world(SceneSpec(.002, slots=[slot]), physics=isaac_backend, render=False, num_envs=2))
    world.write_state({"pieces": {"choice": [1, 0]}})
    # Simulate unexpected motion, without opting out via native_assets.
    view = world._rigid_slots["pieces"].view
    pose = view.get_attribute("rigid_body_pose")
    wp.to_torch(pose)[0, 2] += 1.
    view.set_attribute("rigid_body_pose", pose)
    with pytest.warns(RuntimeWarning, match="parked choice.*pieces"):
        world.reset()
    assert not world._rigid_slots
