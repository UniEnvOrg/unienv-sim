"""Tests limited to the MuJoCo representation; portable tests live in the kit."""

import numpy as np
import pytest

from unienv_sim import ObjectSlot, ObjectSpec, PhysicsSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, asset, initialize
from unienv_sim.plugins import resolve_component
from unienv_sim.state import fields as f
from unienv_sim_mujoco.model import mj


def test_actuator_gear_converts_physical_gains_and_targets():
    world = initialize(make_world(arm_scene(), physics="mujoco", num_envs=2))
    try:
        world.write_state({"arm": {f.JOINT_POS: [[0, -.12]], f.JOINT_VEL: [[0, .35]]}}, [False, True])
        world.set_actuator_targets("arm", "position", [[.24]], actuator_ids=[0], mask=[False, True])
        with pytest.warns(RuntimeWarning, match="switches to per-row MjData stepping"):
            model, (a, b) = world.native
        assert world.native_batch is None
        assert world.native_model(0) is world.native_model(1) is model
        aid = model.actuator("__entity0:bend").id
        jid = world.index["arm"].native_joint_ids[1]
        assert b.ctrl[aid] == pytest.approx(.48)  # gear times target in radians
        assert a.ctrl[aid] != b.ctrl[aid]
        mj.mj_forward(model, b)
        assert b.qfrc_actuator[model.jnt_dofadr[jid]] == pytest.approx(56*(.24+.12)-6*.35, abs=2e-6)
    finally:
        world.close()


def test_slot_parking_is_row_scoped_immobile_and_collision_free():
    box = asset("box.urdf")
    scene = SceneSpec(.02, objects=[ObjectSpec("floor", asset("floor.xml"), fixed=True)],
        slots=[ObjectSlot("slot", [ObjectSpec("a", box), ObjectSpec("b", box)],
                          mode="park", p=[1, 0], pose=Pose((0, 0, .13)))])
    world = initialize(make_world(scene, physics="mujoco", num_envs=2))
    try:
        world.write_state({"slot": {f.SLOT_CHOICE: [1]}}, [False, True])
        model, data = world.native
        parts = world._slots["slot"]
        initial_masks = model.geom_contype.copy()
        saved_parked = np.stack([data[row].qpos[parts[1-row].qroot:parts[1-row].qroot+7] for row in range(2)])
        assert np.linalg.norm(saved_parked[0, :3] - saved_parked[1, :3]) >= 1e6
        for row, sim in enumerate(data):
            hidden = parts[1-row]
            private = world.native_model(row)
            assert not private.geom_contype[hidden.gids].any()
            assert not private.geom_conaffinity[hidden.gids].any()
            assert private.geom_contype[parts[row].gids].any()
            # Put the parked variant on top of the active one and the floor:
            # no collision even when geometric spacing is removed.
            sl = slice(hidden.qroot, hidden.qroot+7)
            sim.qpos[sl] = (0., 0., .04, 1., 0., 0., 0.)
            mj.mj_forward(private, sim)
            assert not np.isin(sim.contact.geom, hidden.gids).any()
            sim.qpos[sl] = saved_parked[row]
            np.testing.assert_array_equal(model.geom_contype, initial_masks)
        for _ in range(190):
            world.step()
        for row, sim in enumerate(data):
            p = parts[1-row]
            np.testing.assert_array_equal(sim.qpos[p.qroot:p.qroot+7], saved_parked[row])
            np.testing.assert_array_equal(sim.qvel[p.vroot:p.vroot+6], 0.)
            assert not np.isin(sim.contact.geom, p.gids).any()
            assert len(sim.contact) > 0
        assert world.capabilities.per_env_collision_toggle
    finally:
        world.close()


def test_contact_force_sign_and_world_frame_on_tilted_plane():
    theta = .45
    quat = (np.cos(theta/2), np.sin(theta/2), 0, 0)
    normal = np.array([0., -np.sin(theta), np.cos(theta)])
    scene = SceneSpec(.02, physics=PhysicsSpec(gravity=tuple(-9.81 * normal)),
        objects=[ObjectSpec("floor", asset("floor.xml"), pose=Pose(quat=quat), fixed=True),
                 ObjectSpec("box", asset("box.urdf"), pose=Pose(tuple(.12*normal), quat))])
    world = initialize(make_world(scene, physics="mujoco"))
    contact = resolve_component("mujoco", "Contact")
    box = contact(world, "box_touch", "box")
    plane = contact(world, "plane_touch", "floor")
    try:
        box.after_reload()
        plane.after_reload()
        for _ in range(240):
            world.step()
        force = box.get_observation()["net_force"][0, 0]
        np.testing.assert_allclose(force, 2*9.81*normal, atol=.05)
        np.testing.assert_allclose(plane.get_observation()["net_force"][0, 0], -force, atol=1e-6)
    finally:
        world.close()


def test_batched_properties_scale_inertia_without_private_models():
    from unienv_sim import Uniform
    from unienv_sim.conformance.scenes import contact_scene

    scene = contact_scene()
    world = initialize(make_world(scene, physics="mujoco", num_envs=3))
    try:
        base = world.native_model(0)
        batch = world.native_batch
        assert batch.expanded("body_mass") is None
        properties = resolve_component("mujoco", "BodyProperties")(world, "properties")
        bid = world.index["box"].native_body_ids[0]
        inertia = base.body_inertia[bid].copy()
        properties.set("box", "mass", [[5.]], [False, True, False])
        private, data = world.native_snapshot(1)
        assert world.native_batch is batch
        np.testing.assert_array_equal(batch.expanded("body_mass")[:, bid], [2., 5., 2.])
        data.qpos[:] = 100
        assert not np.any(batch.bind("qpos")[1] == 100)
        assert private.body_mass[bid] == 5. and base.body_mass[bid] == 2.
        np.testing.assert_allclose(private.body_inertia[bid], inertia * 2.5)
        vroot = world._ordinary["box"].vroot
        world.native_batch.qfrc_applied[:, vroot] = 2.
        dt = world.step()
        np.testing.assert_allclose(world.state()["box"][f.ROOT_TWIST][:,0], 2. * dt / np.array([2.,5.,2.]))
        properties.set("box", "friction", [[.22]], [False, True, False])
        assert world.native_batch is batch
        properties.set("box", "mass", [[3.], [3.], [3.]])
        np.testing.assert_allclose(properties.get("box", "mass"), 3.)
        np.testing.assert_allclose(world.native_model(1).body_inertia[bid], inertia * 1.5)
        np.testing.assert_allclose(private.body_inertia[bid], inertia * 2.5)
    finally:
        world.close()
    scene.objects[1].mass = Uniform(1., 4.)
    other = initialize(make_world(scene, physics="mujoco", num_envs=3), seed=5)
    try:
        props = resolve_component("mujoco", "BodyProperties")(other, "props")
        before = props.get("box", "mass")[:,0]
        assert len(set(before)) == 3
        other.reset(mask=[True, False, True], seed=12)
        after = props.get("box", "mass")[:,0]
        np.testing.assert_allclose(after, other.sampled_scene().values["box"]["mass"], rtol=1e-14)
        assert before[1] == after[1] and before[0] != after[0] and before[2] != after[2]
    finally:
        other.close()


def test_native_fixed_tendon_actuator_uses_canonical_position_target(tmp_path):
    from unienv_sim import Asset

    path = tmp_path / "gripper.xml"
    path.write_text('''<mujoco><worldbody>
      <body name="leader"><joint name="lead" type="slide"/><geom size=".05" mass=".1"/></body>
      <body name="follower"><joint name="follow" type="slide"/><geom size=".05" mass=".1"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="lead" coef="2"/>
      <joint joint="follow" coef="1"/></fixed></tendon>
      <equality><joint joint1="follow" joint2="lead" polycoef=".1 .5 0 0 0"/></equality>
      <actuator><general name="close" tendon="pair" gainprm=".25" biastype="affine"
      biasprm="0 -10 -2"/></actuator></mujoco>''')
    gripper = Asset.load({"*": path, "mujoco": path})
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("gripper", gripper, fixed=True)]), physics="mujoco")
    try:
        initialize(world)
        model, data = world.native
        assert model.actuator_trntype[0] == int(mj.mjtTrn.mjTRN_TENDON)
        world.set_actuator_targets("gripper", "position", [[.02]])
        assert data[0].ctrl[0] == pytest.approx(.02 * 2.5 * 10 / .25)
    finally:
        world.close()
