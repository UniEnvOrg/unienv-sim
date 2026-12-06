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
        model, (a, b) = world.native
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
            with world._collision_masks(row):
                assert not model.geom_contype[hidden.gids].any()
                assert not model.geom_conaffinity[hidden.gids].any()
                assert model.geom_contype[parts[row].gids].any()
            np.testing.assert_array_equal(model.geom_contype, initial_masks)
        for _ in range(190):
            world.step()
        for row, sim in enumerate(data):
            p = parts[1-row]
            np.testing.assert_array_equal(sim.qpos[p.qroot:p.qroot+7], saved_parked[row])
            np.testing.assert_array_equal(sim.qvel[p.vroot:p.vroot+6], 0.)
            assert not np.isin(sim.contact.geom, p.gids).any()
            assert len(sim.contact) > 0
        assert not world.capabilities.per_env_collision_toggle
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
