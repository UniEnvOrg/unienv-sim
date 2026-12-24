"""World, L0/L1 and generic node contracts, independent of native handles."""
from dataclasses import replace

import numpy as np
import pytest
from unienv_interface.space.space_utils.metadata_utils import validate_metadata

from unienv_sim import CameraSpec, Fixed, Intrinsics, ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSpec, Uniform, make_env
from unienv_sim.errors import SelectionError
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode, LinkPoseNode, RootPoseNode, TaskNode, TaskSignals
from unienv_sim.plugins import backends, get_backend
from unienv_sim.state import check_compatible, select
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose
from unienv_sim.state.layout import joint_slices

from .scenes import arm_scene, asset, assert_close, assert_equal, host, initialize


def assert_state(actual, expected, atol=1e-6):
    for entity, fields in expected.items():
        for key, value in fields.items():
            assert_close(actual[entity][key], value, rtol=0, atol=atol, err_msg=f"{entity}.{key}")


class Reach(TaskNode):
    def evaluate(self, state):
        success = state["arm"][f.JOINT_POS][:, -1] > .2
        return TaskSignals(self.backend.astype(success, self.backend.float32), success & False, success)


def _scene(cameras=()):
    arm, box = asset("ball.xml"), asset("box.urdf")
    return SceneSpec(.1, robots=[RobotSpec("arm", arm, base_pose=Pose((0, 0, 2)),
                                          initial_joint_positions={"ball": Fixed((1., 0, 0, 0))})],
                     slots=[ObjectSlot("variant", [ObjectSpec("box", box, pose=Pose((0, .2, 1))),
                                                   ObjectSpec("arm", arm, pose=Pose((0, -.2, 1)), fixed=True)], p=[1, 0], mode="park"),
                            ObjectSlot("shared", [ObjectSpec("box", box), ObjectSpec("duplicate", box)],
                                       p=[0, 1], mode="park")], cameras=cameras)


@pytest.mark.parametrize("pairing", ["fused", "split"])
def test_generic_nodes(create_world, sim_backend, physics, pairing):
    if pairing == "fused" and get_backend(sim_backend).render is None:
        pytest.skip("backend has no fused renderer")
    spec = get_backend(sim_backend)
    renderer = (sim_backend if pairing == "fused" else
                "mujoco" if "mujoco" in spec.families and spec.render is None else "reference-camera")
    if renderer == "mujoco" and "mujoco" not in backends():
        pytest.skip("physics-only split camera test requires the MuJoCo renderer plugin")
    scene = replace(_scene([CameraSpec("front", (32, 24), Intrinsics(20, 20, 15.5, 11.5),
                                       outputs={"rgb": None, "depth": None})]), slots=[])
    world = create_world(scene, render=renderer, num_envs=3, seed=11)
    env = make_env(world, [JointStateNode(world, "joints", "arm"),
                           JointStateNode(world, "only_ball", "arm", joints=["ball"]),
                           ActuatorTargetNode(world, "act", "arm", joints=["slide"], normalized=True),
                           LinkPoseNode(world, "tip", "arm", links=["tip"]),
                           RootPoseNode(world, "root", "arm"), CameraNode(world, "front", "front"),
                           Reach(world, success_terminates=False, max_episode_steps=2)])
    try:
        _, obs, info = env.reset(seed=11)
        for space in (world.state_space, env.action_space, env.observation_space):
            validate_metadata(space)
        assert info["success"].tolist() == [False] * 3
        assert obs["joints"]["joint_position"].shape == (3, 5)
        assert obs["joints"]["joint_velocity"].shape == (3, 4)
        assert obs["only_ball"]["joint_velocity"].shape == (3, 3)
        assert env.action_space.metadata["actuator_names"] == ("drive",)
        assert obs["front"]["rgb"].shape == (3, 24, 32, 3)
        assert obs["front"]["depth"].shape == (3, 24, 32)
        assert env.observation_space["front"]["depth"].metadata["renderer"].startswith(renderer + ".")
        assert world.roles == ({"physics", "render"} if pairing == "fused" else {"physics"})
        assert obs["root"]["pose"].shape == (3, 7)
        mask = np.array([False, True, False])
        targets = world.backend.asarray([[.4], [-1.], [.2]], dtype=world.backend.float32, device=world.device)
        _, reward, terminated, truncated, info = env.step(targets)
        assert_close(world.state()["arm"][f.ACTUATOR_TARGET_POS][:, 1], [.7, 0, .6])
        assert_equal(host(reward).astype(bool), info["success"])
        assert not terminated.any() and not truncated.any()
        _, _, _, truncated, _ = env.step(targets)
        assert truncated.all()
        saved, packed = select(world.state()), select(world.state(mask=mask))
        world.write_state({"arm": {f.JOINT_POS: np.array([[1, 0, 0, 0, .7]])}}, mask=mask)
        world.write_state(packed, mask=mask)
        assert_state(world.state(), saved)
        _, reset_obs, _ = env.reset(mask=mask, seed=31)
        assert reset_obs["joints"]["joint_position"].shape == (1, 5)
        assert_equal(world.state()["arm"][f.JOINT_POS][~mask], saved["arm"][f.JOINT_POS][~mask])
    finally:
        env.close()


@pytest.mark.parametrize("mode", ["park", "native"])
def test_shared_slot_write_is_a_patch(create_world, physics, mode):
    if mode not in physics.capabilities.slot_modes:
        pytest.skip(f"{mode} slot mode not declared")
    box = asset("box.urdf")
    choices = [ObjectSpec("a", box, pose=Pose((.25, .125, .375))),
               ObjectSpec("b", box, pose=Uniform(Pose((.5, .25, .125)), Pose((.75, .25, .125))))]
    if mode == "park":
        choices.append(ObjectSpec("fixed", box, fixed=True))
    slot = ObjectSlot("item", choices, p=[1] + [0] * (len(choices) - 1), pose=Pose((1., 2., 3.)),
                      allow_empty=True, mode=mode)
    world = initialize(create_world(SceneSpec(.02, slots=[slot]), num_envs=3))
    middle = [False, True, False]
    initial = world.state()
    a = [1.25, 2.125, 3.375, 1., 0., 0., 0.]
    values = world.sampled_scene().values["item"]
    b = compose_pose(values["pose"], values["choices"]["b"]["pose"])[1]
    moved, other = [4., 5., 6., 1., 0., 0., 0.], [7., 8., 9., 1., 0., 0., 0.]
    twist = [.25, -.5, 1., .5, .25, -.25]
    zero = [0.] * 6

    def switch(choice, expected, velocity, **fields):
        world.write_state({"item": {f.SLOT_CHOICE: [choice], **fields}}, mask=middle)
        item = world.state()["item"]
        assert_equal(item[f.SLOT_CHOICE], [0, choice, 0])
        assert_close(item[f.ROOT_POSE], [a, expected, a])
        assert_close(item[f.ROOT_TWIST], [zero, velocity, zero])

    switch(1, a, zero)  # never used: inherit A, not B's authored pose
    world.write_state({"item": {f.ROOT_POSE: [moved], f.ROOT_TWIST: [twist]}}, mask=middle)
    switch(0, moved, twist)
    switch(1, moved, twist)
    switch(0, other, twist, root_pose=[other])
    switch(1, other, twist)  # B's former pose is not restored
    if mode == "park":
        switch(2, other, zero)
        switch(1, other, zero)
    world.write_state({"item": {f.ROOT_TWIST: [twist]}}, mask=middle)
    world.write_state({"item": {f.SLOT_CHOICE: [-1]}}, mask=middle)
    # Empty and occupied rows in one packed write: only the former starts anew.
    world.write_state({"item": {f.SLOT_CHOICE: [1, 1]}}, mask=[True, True, False])
    item = world.state()["item"]
    assert_equal(item[f.SLOT_CHOICE], [1, 1, 0])
    # The sampled pose is float64; engines may store it as float32 world coordinates.
    assert_close(item[f.ROOT_POSE], [a, b, a], atol=1e-6)
    assert_close(item[f.ROOT_TWIST], [zero] * 3)
    world.write_state(initial)
    assert_state(world.state(), initial)


def test_park_slots(create_world, physics):
    if "park" not in physics.capabilities.slot_modes:
        pytest.skip("park slot mode not declared")
    scene = _scene()
    scene.slots[0].pose = Pose((1., 2., 3.))
    world = initialize(create_world(scene, num_envs=3, seed=11))
    initial = world.state()
    assert set(initial["variant"]) == {f.SLOT_CHOICE, f.ROOT_POSE, f.ROOT_TWIST}
    assert "shared.duplicate" not in initial and initial["shared"]["choice"].tolist() == [1, 1, 1]
    assert initial["variant.box"]["active"].tolist() == [True] * 3
    assert initial["variant.arm"]["active"].tolist() == [False] * 3
    mask = np.array([False, True, False])
    moved = [4., 5., 6., 1., 0., 0., 0.]
    world.write_state({"variant": {f.ROOT_POSE: [moved]}}, mask)
    world.write_state({"variant.arm": {f.ACTIVE: np.array([True])}}, mask)
    state = world.state()
    assert state["variant"]["choice"].tolist() == [0, 1, 0]
    assert_equal(state["variant"][f.ROOT_POSE][1], state["variant.arm"][f.ROOT_POSE][1])
    assert_close(state["variant"][f.ROOT_POSE][1], [1., 1.8, 4., 1., 0., 0., 0.])
    world.write_state({"variant": {f.SLOT_CHOICE: [0]}}, mask)
    assert_close(world.state()["variant"][f.ROOT_POSE][1], moved)
    from unienv_sim.world.build_report import slot_decision

    choice = slot_decision(world.capabilities, world.backend_name, "variant", "park")
    if choice.category in {"mapped", "approximated"}:
        item, = world.build_report()["slots"]["variant"]["fallbacks"]
        assert item["category"] == choice.category
        assert item["detail"] == choice.detail


def test_canonical_order_fk_and_actuator_mask(create_world, physics):
    world = initialize(create_world(arm_scene(), num_envs=3))
    ir = world.asset_ir("arm")
    idx, space = world.index["arm"], world.state_space["arm"]
    assert idx.joint_names == tuple(j.name for j in ir.movable_joints) == ("shoulder", "elbow")
    assert idx.body_names == tuple(b.name for b in ir.links)
    assert space[f.JOINT_POS].metadata["joint_slices"] == joint_slices(ir)
    assert tuple(space[f.ACTUATOR_TARGET_POS].metadata["actuator_names"]) == ("bend", "raise")
    mask = np.array([True, False, True])
    q = np.array([[.3, -.1], [.2, .5]])
    world.write_state({"arm": {f.JOINT_POS: q}}, mask)
    world.set_actuator_targets("arm", "position", [[.52], [-.8]], actuator_ids=[0], mask=mask)
    state = world.state()
    assert_close(state["arm"][f.ACTUATOR_TARGET_POS], [[.52, 0], [.15, 0], [-.8, 0]])
    assert_close(state["arm"][f.JOINT_POS][mask], q)
    assert_close(state["arm"][f.JOINT_POS][~mask], [[0, .15]])
    expected = body_poses_from_joints(ir, host(state["arm"][f.ROOT_POSE]), host(state["arm"][f.JOINT_POS]))
    assert_close(world.body_poses("arm"), expected, atol=1e-6)
    if physics.capabilities.body_pose_in_state:
        assert f.BODY_POSE in state["arm"]
    empty = np.zeros(3, bool)
    world.write_state({"arm": {f.JOINT_POS: np.empty((0, 2))}}, empty)
    assert world.state(mask=empty)["arm"][f.JOINT_POS].shape == (0, 2)
    assert_state(world.state(), state, atol=0)


def test_state_mapping_is_not_the_world_cache(create_world, physics):
    world = initialize(create_world(arm_scene(), num_envs=2))
    state = world.state()
    arm = state.pop("arm")
    joint_pos = arm.pop(f.JOINT_POS)
    assert_close(world.state()["arm"][f.JOINT_POS], host(joint_pos), atol=0)
    arm_again = world.state()["arm"]
    arm_again.clear()
    arm_again["not_a_state_field"] = joint_pos
    assert "not_a_state_field" not in world.state()["arm"]
    assert_close(world.state()["arm"][f.JOINT_POS], host(joint_pos), atol=0)


def test_state_transfer_and_reload_stages(create_world, physics, monkeypatch):
    scene = arm_scene()
    world = create_world(scene, num_envs=3)
    world.freeze_scene()
    events = []
    def spy(name):
        original = getattr(world, name)
        def hook(*args, **kwargs):
            events.append(name)
            return original(*args, **kwargs)
        monkeypatch.setattr(world, name, hook)
    for event in ("build", "prepare", "compile", "write_state", "reload_envs"):
        spy(event)
    world.reload(seed=7)
    assert events == ["build"]
    world.reload_stage2()
    assert events == ["build", "prepare"]
    world.after_reload()
    assert events == ["build", "prepare", "compile", "write_state"]
    original = host(world.state()["arm"][f.JOINT_POS]).copy()
    mask = np.array([False, True, False])
    world.write_state({"arm": {f.JOINT_POS: [[.4, .6]]}}, mask)
    space = world.state_space
    saved = _state_on_host(select(world.state()))
    if physics.capabilities.worlds_per_process != 1:
        other = initialize(create_world(scene, num_envs=3))
        assert check_compatible(space, other.state_space).ok
        other.write_state(saved)
        assert_state(other.state(), saved)
    if physics.capabilities.masked_reload:
        events.clear()
        world.reload(mask=mask)
        world.reload_stage2(mask=mask)
        world.after_reload(mask=mask)
        assert events == ["reload_envs", "prepare", "write_state"]
        assert_equal(world.state()["arm"][f.JOINT_POS], original)
    else:
        with pytest.raises((ValueError, NotImplementedError), match="(?i)masked|mask"):
            world.reload(mask=mask)
    events.clear()
    initialize(world, seed=7)
    assert events == ["build", "prepare", "compile", "write_state"]
    assert_equal(world.state()["arm"][f.JOINT_POS], original)

    if physics.capabilities.worlds_per_process == 1:
        world.close()
        other = initialize(create_world(scene, num_envs=3))
        assert check_compatible(space, other.state_space).ok
        other.write_state(saved)
        assert_state(other.state(), saved)


def _state_on_host(state):
    return {name: {key: host(value).copy() for key, value in fields.items()}
            for name, fields in state.items()}


def test_masked_seed_and_determinism(create_world, physics):
    from unienv_sim import Uniform

    scene = arm_scene()
    scene.robots = [replace(scene.robots[0], initial_joint_positions={"elbow": Uniform(-.5, .5)})]
    mask = np.array([False, True, True])

    def rehearsal(reset_mask):
        world = create_world(scene, num_envs=3, seed=11)
        world.freeze_scene()
        original = world.seed_rng
        calls = []

        def seed_hook(*args, **kwargs):
            calls.append((args, kwargs))
            return original(*args, **kwargs)

        world.seed_rng = seed_hook
        try:
            initialize(world)
            initial = _state_on_host(world.state())
            world.reset(seed=99, mask=reset_mask)
            after = _state_on_host(world.state())
            count = {"none": 0, "global": 1, "per_env": 2}
            assert len(calls) == count[physics.capabilities.seeding]
            seeds = calls[-1][0][0] if physics.capabilities.seeding == "per_env" else None
            trajectory = []
            if physics.capabilities.deterministic != "none":
                world.reset(seed=15)
                world.set_actuator_targets("arm", "position", np.repeat([[.2, .45]], 3, axis=0))
                for _ in range(24):
                    world.step()
                    trajectory.append(_state_on_host(world.state()))
            return initial, after, seeds, trajectory
        finally:
            world.close()

    initial, masked, seeds_a, trajectory_a = rehearsal(mask)
    repeated, full, seeds_b, trajectory_b = rehearsal(None)
    assert_state(repeated, initial, atol=0)
    assert_equal(masked["arm"][f.JOINT_POS][mask], full["arm"][f.JOINT_POS][mask])
    assert_equal(masked["arm"][f.JOINT_POS][~mask], initial["arm"][f.JOINT_POS][~mask])
    if seeds_a is not None:
        assert_equal(seeds_a, seeds_b[mask])
    for a, b in zip(trajectory_a, trajectory_b, strict=True):
        assert_state(a, b, atol=0 if physics.capabilities.deterministic == "bitwise" else 1e-6)


def test_planar_initial_coordinates(create_world, physics):
    if "planar" in physics.capabilities.unsupported_internal_joints:
        pytest.skip("backend does not implement internal planar joint coordinates")
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link

    ir = AssetIR("planar", "base", (Link("base"), Link("platform", Inertial(.5, inertia=(.1,.1,.1,0,0,0)))), (
        Joint("plane", "planar", "base", "platform"),
    ))
    platform = Asset(ir)
    scene = SceneSpec(.1, robots=[RobotSpec("default", platform), RobotSpec("explicit", platform,
                                  initial_joint_positions={"plane": Fixed((.2, .3, np.pi / 2))})])
    world = create_world(scene, num_envs=2)
    env = make_env(world, [JointStateNode(world, "q", "explicit"), LinkPoseNode(world, "link", "explicit", ["platform"])])
    try:
        _, obs, _ = env.reset()
        assert_equal(world.state()["default"][f.JOINT_POS], np.zeros((2, 3)))
        assert_close(obs["q"]["joint_position"], [[.2, .3, np.pi / 2]] * 2)
        assert_close(obs["link"]["position"], [[[-.3, .2, 0]]] * 2, atol=1e-7)
    finally:
        env.close()


def test_floating_root_coordinates(create_world, physics):
    floating = asset("free_base.xml")
    assert floating.ir.root == "moving" and not floating.ir.movable_joints
    # A non-identity orientation distinguishes world root angular velocities
    # from MuJoCo's child-frame native free angular velocity.
    q = np.sqrt(.5)
    scene = SceneSpec(.02, objects=[ObjectSpec("base", floating, pose=Pose((1, 2, 3), (q, 0, 0, q)))])
    w = initialize(create_world(scene, num_envs=2))
    mask = np.array([False, True])
    update = {"base": {f.ROOT_TWIST: [[.2, -.3, .4, .5, -.6, .7]]}}
    w.write_state(update, mask=mask)
    assert_state(w.state(mask=mask), update)


def test_floating_internal_coordinates(create_world, physics):
    if "floating" in physics.capabilities.unsupported_internal_joints:
        pytest.skip("backend does not implement internal floating joint coordinates")
    internal = asset("free_joint.xml")
    assert joint_slices(internal.ir) == {"free": (0, 7, 0, 6)}
    q = np.sqrt(.5)
    scene = SceneSpec(.02, objects=[ObjectSpec("internal", internal, fixed=True, pose=Pose((2, 1, 3)))])
    w = initialize(create_world(scene, num_envs=2))
    mask = np.array([False, True])
    update = {"internal": {
        f.JOINT_POS: [[.05, -.03, .11, q, 0, q, 0]], f.JOINT_VEL: [[.1, -.2, .3, .4, .5, -.6]]}}
    w.write_state(update, mask=mask)
    assert_state(w.state(mask=mask), update)
    snapshot = w.state()
    expected = body_poses_from_joints(internal.ir, host(snapshot["internal"][f.ROOT_POSE]), host(snapshot["internal"][f.JOINT_POS]))
    assert_close(w.body_poses("internal"), expected, atol=1e-6)


def test_randomized_slot_and_choice_pose_build(create_world, sim_backend, physics):
    if "mujoco" not in get_backend(sim_backend).families:
        pytest.skip("MuJoCo-family shared assembly")
    modes = physics.capabilities.slot_modes or frozenset()
    mode = "park" if "park" in modes else "reload"
    choice = ObjectSpec("box", asset("box.urdf"),
                        pose=Uniform(Pose((.2, 0., .2)), Pose((.6, 0., .2))))
    slot = ObjectSlot("slot", [choice], pose=Uniform(Pose((0., -1., .8)), Pose((0., -.4, .8))), mode=mode)
    world = initialize(create_world(SceneSpec(.02, slots=[slot]), num_envs=3))
    values = world.sampled_scene().values["slot"]
    expected = compose_pose(values["pose"], values["choices"]["box"]["pose"])
    actual = host(world.state()["slot"][f.ROOT_POSE])
    np.testing.assert_allclose(actual, expected, atol=1e-6, rtol=0.)
    assert np.ptp(actual[:, 0]) > 0 and np.ptp(actual[:, 1]) > 0
    world.step()
    stepped = host(world.state()["slot"][f.ROOT_POSE])
    assert np.isfinite(stepped).all()
    np.testing.assert_allclose(stepped[:, :2], expected[:, :2], atol=1e-6, rtol=0.)


def test_empty_slot_refuses_reload_at_composition(create_world, physics):
    from unienv_sim.errors import UnsupportedError

    if "reload" not in physics.capabilities.slot_modes:
        pytest.skip("backend does not implement reload slots")
    slot = ObjectSlot("slot", [ObjectSpec("a", asset("box.urdf"))], mode="reload", allow_empty=True)
    with pytest.raises(UnsupportedError, match="allow_empty=True.*not reload"):
        initialize(create_world(SceneSpec(.02, slots=[slot])))


def test_empty_slot_parks_every_choice_and_isolates_rows(create_world, physics):
    from unienv_sim.errors import UnsupportedError

    modes = physics.capabilities.slot_modes
    slot = ObjectSlot("slot", [ObjectSpec("box", asset("box.urdf"), pose=Pose((0., 0., 1.))),
                               ObjectSpec("arm", asset("arm.xml"), pose=Pose((0., 0., 2.)))],
                      p=[1., 0.], allow_empty=True)
    scene = SceneSpec(.02, slots=[slot])
    if not modes & {"park", "native"}:
        with pytest.raises(UnsupportedError, match="allow_empty|object slots"):
            initialize(create_world(scene))
        pytest.skip("backend has no park or native slot mode; build refusal verified")
    world = initialize(create_world(scene, num_envs=3))
    middle = [False, True, False]
    other = [True, False, True]
    initial = world.state()
    assert_equal(initial["slot"][f.SLOT_CHOICE], [0, 0, 0])
    world.write_state({"slot": {f.SLOT_CHOICE: [-1]}}, mask=middle)
    parked = world.state()
    assert_equal(parked["slot"][f.SLOT_CHOICE], [0, -1, 0])
    assert_close(parked["slot"][f.ROOT_POSE][1], [0., 0., 0., 1., 0., 0., 0.])
    assert_state(world.state(other), {name: {k: host(v)[other] for k, v in data.items()}
                                      for name, data in initial.items()})
    assert_equal(parked["slot.box"][f.ACTIVE], [True, False, True])
    assert_equal(parked["slot.arm"][f.ACTIVE], [False, False, False])
    for _ in range(3):
        world.step()
    assert_state(world.state(middle), {name: {k: host(v)[middle] for k, v in data.items()}
                                       for name, data in parked.items()})
    world.write_state(parked)
    assert_equal(world.state()["slot"][f.SLOT_CHOICE], [0, -1, 0])
    checkpoint = world.native_state() if world.capabilities.native_checkpoint else None
    world.write_state({"slot": {f.SLOT_CHOICE: [0]}}, mask=middle)
    assert_equal(world.state()["slot.box"][f.ACTIVE], [True, True, True])
    assert_close(world.state()["slot"][f.ROOT_POSE][1], parked["slot.box"][f.ROOT_POSE][1])
    if checkpoint is not None:
        world.write_native_state(checkpoint)
        assert_equal(world.state()["slot"][f.SLOT_CHOICE], [0, -1, 0])
        assert_equal(world.state()["slot.box"][f.ACTIVE], [True, False, True])


def test_reload_slot_is_batch_wide_and_immutable_until_reload(create_world, physics):
    if "reload" not in physics.capabilities.slot_modes:
        pytest.skip("reload slot mode not declared")
    box = asset("box.urdf")
    slot = ObjectSlot("slot", [ObjectSpec("a", box, pose=Pose((0, 0, 1))),
                               ObjectSpec("b", box, pose=Pose((0, 0, 2)))], mode="reload", p=[0, 1])
    scene = SceneSpec(.02, slots=[slot])
    w = initialize(create_world(scene, num_envs=3))
    assert w.state()["slot"]["choice"].tolist() == [1, 1, 1]
    w.write_state({"slot": {"choice": [1]}}, mask=[True, False, False])
    with pytest.raises(SelectionError, match="reload"):
        w.write_state({"slot": {"choice": [0]}}, mask=[True, False, False])
    assert_equal(w.state()["slot"][f.SLOT_CHOICE], [1, 1, 1])
    w.reset(mask=[True, False, True])
    assert w.state()["slot"]["choice"].tolist() == [1, 1, 1]
    slot.p = [1, 0]
    initialize(w)
    assert w.state()["slot"]["choice"].tolist() == [1, 1, 1]
    # Rebuilding a different scene never requires two simultaneous worlds.
    w.close()
    replacement = initialize(create_world(scene, num_envs=3))
    assert replacement.state()["slot"]["choice"].tolist() == [0, 0, 0]
    assert_close(replacement.state()["slot"]["root_pose"][:, 2], 1)


def test_masked_fixed_root_writes_move_links_and_collisions(create_world, sim_backend, physics):
    """Teleport fixed roots in one environment without changing their fixed dynamics."""
    if get_backend(sim_backend).purpose == "testing":
        pytest.skip("requires contact dynamics, not a testing backend")
    box = asset("box.urdf")
    scene = SceneSpec(.02, robots=[RobotSpec("arm", asset("ball.xml"), base_pose=Pose((-2., 0., 1.)))],
                      objects=[ObjectSpec("support", box, fixed=True, pose=Pose((-.6, 0., 0.))),
                               ObjectSpec("falling", box, pose=Pose((.6, 0., .55)))])
    world = create_world(scene, num_envs=2)
    initialize(world)
    mask = np.array([False, True])
    before = host(world.body_poses("arm")).copy()
    world.write_state({"support": {f.ROOT_POSE: [[.6, 0., 0., 1., 0., 0., 0.]]},
                       "arm": {f.ROOT_POSE: [[-2., .7, 1., 1., 0., 0., 0.]]}}, mask=mask)
    after = host(world.body_poses("arm"))
    # Test the full articulation, not just the root read-back.
    assert after.shape[1] > 1
    assert_close(after[0], before[0], atol=1e-6)
    assert_close(after[1, :, :3] - before[1, :, :3],
                 np.broadcast_to([0., .7, 0.], after[1, :, :3].shape), atol=1e-6)
    assert_close(after[1, :, 3:], before[1, :, 3:], atol=1e-6)
    assert_close(world.state()["support"][f.ROOT_POSE][:, 0], [-.6, .6], atol=1e-6)
    for name in ("support", "arm"):
        try:
            world.write_state({name: {f.ROOT_TWIST: [[.1, 0., 0., 0., 0., 0.]]}}, mask=mask)
        except ValueError as exc:
            assert "fixed" in str(exc).lower() or "twist" in str(exc).lower()
        assert_close(world.state()[name][f.ROOT_TWIST], 0.)
    for _ in range(round(.65 / world.world_timestep)):
        world.step()
    z = host(world.state()["falling"][f.ROOT_POSE])[:, 2]
    assert z[0] < -.25, z
    assert z[1] == pytest.approx(.18, abs=.02)
    assert abs(host(world.state()["falling"][f.ROOT_TWIST])[1, 2]) < .07
