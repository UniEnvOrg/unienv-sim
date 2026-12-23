from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim._reference.backend import MemoryAsset
from unienv_sim.assets import (
    Actuator,
    AssetIR,
    Frame,
    Joint,
    JointCoupling,
    JointLimits,
    Link,
)
from unienv_sim.conformance.controllers import (
    check_controller_contract,
    contract_arm,
    track_reference_trajectories,
)
from unienv_sim.controllers import (
    EEFPoseController,
    MinkIK,
    PortableIK,
    PyRokiIK,
)
from unienv_sim.state import fields as f
from unienv_sim.state.compat import check_compatible, select
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose


def test_debug_eef_checks_shape_then_finiteness_before_ik():
    class Solver:
        def setup(self, ir, links, joints):
            pass

        def solve(self, *args, **kwargs):
            pytest.fail("Invalid action reached IK")

    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(_branches()))])
    world = make_world(scene, physics="reference", debug=True)
    ctrl = EEFPoseController(world, "pick", "arm", ("left_tcp", "right"), gripper_joints=("finger",), solver=Solver())
    with make_env(world, [ctrl]) as env:
        env.reset()
        action = np.full(ctrl.action_space.shape, np.inf)
        with pytest.raises(ValueError, match="Expected 'pick' action shape"):
            ctrl.set_next_action(action[0])
        with pytest.raises(ValueError, match="Expected finite action values"):
            env.step(action)


@pytest.mark.parametrize("cap", [.4, None])
def test_eef_speed_caps_position_commands_not_measured_joints(cap):
    class FixedIK:
        home_retry_rows = np.array([True, False])

        def setup(self, ir, links, joints):
            pass

        def solve(self, target_poses, q_init, mask=None, **kwargs):
            return np.broadcast_to([.8, .4], q_init.shape)

    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(_branches()))])
    world = make_world(scene, physics="reference", num_envs=2)
    ctrl = EEFPoseController(world, "pick", "arm", ("left_tcp", "right"), gripper_joints=("finger",),
                             solver=FixedIK(), max_joint_speed=cap)
    with make_env(world, [ctrl]) as env:
        env.reset()
        assert ctrl.action_space.metadata.get("max_joint_speed") == cap
        previous = np.array([[.02, -.2, .5], [.07, .45, .87]], dtype=np.float32)
        world.write_state({"arm": {f.ACTUATOR_TARGET_POS: previous}})
        action = np.zeros((2, 13), dtype=np.float32)
        action[:, -1] = .05
        ctrl.set_next_action(action)
        ctrl.pre_environment_step(scene.control_dt)
        target = world.state()["arm"][f.ACTUATOR_TARGET_POS]
        delta = target.astype(np.float64) - previous
        if cap is not None:
            assert np.all(np.abs(delta) <= cap * scene.control_dt)
            np.testing.assert_allclose(delta, [[.008, .008, .008], [-.008, -.008, -.008]], atol=1e-7)
        else:
            # The home retry limits the two arm drives, not the gripper or the other row.
            np.testing.assert_allclose(delta, [[.03, .002, .02], [-.02, -.05, -.07]], atol=1e-7)
        assert ctrl.get_info()["unreachable"].all()


def test_eef_home_lane_rate_and_mixed_rows():
    class FixedIK:
        def setup(self, ir, links, joints):
            pass

        def solve(self, target_poses, q_init, mask=None, **kwargs):
            return np.full_like(q_init, .8)

    ir = replace(_branches(), keyframes={"home": {"left": -.2}})
    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(ir), initial_joint_positions={"left": .5})])
    world = make_world(scene, physics="reference", num_envs=2)
    ctrl = EEFPoseController(world, "pick", "arm", "left_tcp", joints=("left",), gripper_joints=("finger",),
                             solver=FixedIK(), home_joint_speed=1.5)
    with make_env(world, [ctrl]) as env:
        env.reset()
        assert ctrl.action_space.shape == (2, 8)
        assert ctrl.action_space.metadata["names"][-1] == "joint_home"
        assert dict(ctrl.action_space.metadata["home_joints"]) == {"left": -.2}
        action = np.zeros((2, 8), dtype=np.float32)
        action[:, -2] = [.05, .06]
        action[0, -1] = 1.
        for step in range(26):
            ctrl.set_next_action(action)
            ctrl.pre_environment_step(scene.control_dt)
            position = world.state()["arm"][f.ACTUATOR_TARGET_POS]
            # No physics step: even with measured q held at .5, the rate cap
            # progresses from the previous command and stops at the keyframe.
            np.testing.assert_allclose(position[:, [0, 2]], [[.05, max(-.2, .5 - (step + 1) * .03)], [.06, .8]],
                                       atol=1e-6)
            np.testing.assert_array_equal(ctrl.get_info()["unreachable"], [False, True])
        ctrl.set_next_action(np.zeros_like(action))
        ctrl.pre_environment_step(scene.control_dt)
        np.testing.assert_allclose(world.state()["arm"][f.ACTUATOR_TARGET_POS][:, 2], .8)


def test_controller_contract_on_reference():
    pytest.importorskip("mink")
    cases = check_controller_contract(lambda scene: make_world(scene, physics="reference", num_envs=2),
                                      MemoryAsset, solver_factory=MinkIK)
    assert len(cases) == 8


def _branches():
    links = tuple(Link(name) for name in ("root", "platform", "left", "right", "finger"))
    joints = (Joint("stage", "prismatic", "root", "platform", axis=(0, 2, 0), default_position=.12),
              Joint("left", "revolute", "platform", "left", origin=Pose((.1, .1, 0)), axis=(0, 0, 3),
                    pivot=(.05, 0, 0), default_position=.4, limits=JointLimits(-.9, .9)),
              Joint("right", "prismatic", "platform", "right", axis=(1, 0, 0), limits=JointLimits(-.5, .5)),
              Joint("finger", "prismatic", "left", "finger", axis=(1, 0, 0), limits=JointLimits(0, .08)))
    frames = (Frame("left_tcp", "left", Pose((.2, 0, 0), (.5, .5, .5, .5))),)
    acts = tuple(Actuator(f"{name}_servo", name, "position", kp=100, kd=10) for name in ("finger", "right", "left"))
    return AssetIR("branches", "root", links, joints, frames, acts)


@pytest.mark.parametrize("impl", [MinkIK, PyRokiIK])
def test_batched_ik_matches_ir_for_pivot_reference_frame_and_uncontrolled_ancestor(impl):
    pytest.importorskip(impl.name)
    ir = _branches()
    actual = np.array([[.19, .3, .2, 0], [.16, .5, .1, 0], [.11, .67, -.2, 0]], dtype=np.float32)
    root = np.tile([0., 0., 0., 1., 0., 0., 0.], (len(actual), 1))
    poses = body_poses_from_joints(ir, root, actual)[:, [2, 3]]
    poses[:, 0] = compose_pose(poses[:, 0], np.array([.2, 0, 0, .5, .5, .5, .5]))
    solver = impl()
    solver.setup(ir, ("left_tcp", "right"), ("right", "left"))
    init = np.zeros((len(actual), 2), dtype=np.float32)
    result = solver.solve(poses, init, mask=np.array([True, False, True]), joint_pos=actual)
    np.testing.assert_allclose(result, actual[[0, 2]][:, [2, 1]], atol=1e-5)
    if impl is PyRokiIK:
        solver = PortableIK()
        solver.setup(ir, ("left_tcp", "right"), ("right", "left"), num_envs=3)
        np.testing.assert_allclose(solver.solve(poses, init, [False, True, False], joint_pos=actual),
                                   actual[1:2, [2, 1]], atol=1e-5)
        assert solver.name == "pyroki"
    assert solver.solve(poses, init, mask=np.zeros(3, dtype=bool)).shape == (0, 2)
    with pytest.raises(ValueError, match="boolean"):
        solver.solve(poses, init, mask=[1, 0, 1])
    with pytest.raises(ValueError, match="nonzero"):
        solver.solve(np.zeros_like(poses), init)


def test_multilink_gripper_and_l1_state_roundtrip_with_mask():
    pytest.importorskip("pyroki")
    ir = _branches()
    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(ir), initial_joint_positions={"stage": .27})])
    world = make_world(scene, physics="reference", num_envs=3)
    ctrl = EEFPoseController(world, "pick", "arm", ("left_tcp", "right"), joints=("right", "left"),
                             rotation="quat_wxyz", solver="portable", gripper_joints=("finger",))
    env = make_env(world, [ctrl], render_mode=None)
    try:
        env.reset()
        assert ctrl.action_space.metadata["solver"] == "pyroki"
        arm = world.state()["arm"]
        np.testing.assert_array_equal(arm[f.CONTROLLER]["pick"], arm[f.JOINT_POS][:, [1, 2]])
        assert ctrl.action_space.metadata["joint_names"] == ("left", "right")
        assert world.state_space["arm"][f.CONTROLLER]["pick"].metadata["names"] == ("left", "right")
        assert f.CONTROLLER not in select(world.state(), "L0")["arm"]
        action = np.zeros((3, 15), dtype=np.float32)
        origin = world.body_poses("arm")[:, 2]
        # From default q, rotating the left link around its pivot moves the TCP.
        q = arm[f.JOINT_POS].copy()
        q[:, 1] += .11
        root = arm[f.ROOT_POSE]
        start = compose_pose(origin, np.array([.2, 0, 0, .5, .5, .5, .5]))
        end = compose_pose(body_poses_from_joints(ir, root, q)[:, 2], np.array([.2, 0, 0, .5, .5, .5, .5]))
        action[:, :3] = end[:, :3] - start[:, :3]
        action[:, 3:7] = [np.cos(.055), 0, 0, np.sin(.055)]
        action[:, 7:11] = [.1, 0, 0, 1]
        action[:, -1] = .13
        env.step(action)
        arm = world.state()["arm"]
        assert not ctrl.get_info()["unreachable"].any()
        np.testing.assert_allclose(arm[f.JOINT_POS], np.tile([.27, .51, .1, .08], (3, 1)), atol=2e-5)
        snapshot = select(world.state(), "L1")
        mask = np.array([True, False, True])
        env.reset(mask=mask)
        reset = world.state()["arm"][f.CONTROLLER]["pick"]
        np.testing.assert_allclose(reset, [[.4, 0], [.51, .1], [.4, 0]], atol=2e-5)
        saved = snapshot["arm"][f.CONTROLLER]["pick"]
        world.write_state({"arm": {f.CONTROLLER: {"pick": saved[mask]}}}, mask=mask)
        np.testing.assert_array_equal(world.state()["arm"][f.CONTROLLER]["pick"], saved)
        np.testing.assert_array_equal(world.state(mask)["arm"][f.CONTROLLER]["pick"], saved[mask])
        with pytest.raises(ValueError, match="Invalid shape"):
            world.write_state({"arm": {f.CONTROLLER: {"pick": saved}}}, mask)
    finally:
        env.close()


def test_native_override_dispatch_through_registry(monkeypatch):
    from unienv_sim.plugins import BackendSpec, registry

    class Native(EEFPoseController):
        def __init__(self, *args, solver, **kwargs):
            assert solver == "native"
            super().__init__(*args, solver=MinkIK(), **kwargs)

    original = registry.get_backend("reference")
    spec = BackendSpec("native-test", original.contracts,
                       physics=replace(original.physics, overrides={"EEFPoseController": "local:Native"}))
    monkeypatch.setitem(registry._RUNTIME, spec.name, spec)
    world = make_world(SceneSpec(.01), physics=spec.name)
    monkeypatch.setattr(registry, "load_symbol", lambda path: Native)
    assert type(EEFPoseController(world, "eef", "arm", "tcp")) is Native
    assert type(EEFPoseController(world, "eef", "arm", "tcp", solver="native")) is Native
    assert type(EEFPoseController(world, "eef", "arm", "tcp", impl="generic")) is EEFPoseController
    portable = EEFPoseController(world, "eef", "arm", "tcp", solver="portable")
    assert type(portable) is EEFPoseController and isinstance(portable.solver, PortableIK)
    world = make_world(SceneSpec(.01), physics="reference")
    with pytest.raises(ValueError, match="No native"):
        EEFPoseController(world, "eef", "arm", "tcp", solver="native")


@pytest.mark.parametrize("impl", [MinkIK, PyRokiIK])
def test_ik_projects_unreachable_position_and_keeps_better_checkpoint(impl, monkeypatch):
    pytest.importorskip(impl.name)
    ir = contract_arm()
    ir = replace(ir, actuators=tuple(replace(a, gear=-2., ctrl_range=(-.8, .8)) if a.joint == "q0" else a
                                     for a in ir.actuators))
    solver = impl()
    solver.setup(ir, ["tcp"], ["q0", "q3", "q4", "q5"])
    target = np.array([[[2., 0., 0., 0., 0., 0., 1.]]], dtype=np.float32)
    solved = solver.solve(target, np.zeros((1, 4), dtype=np.float32))
    assert np.isfinite(solved).all() and solved[0, 0] == pytest.approx(.4, abs=1e-6)
    assert (np.abs(solved[0, 1:]) <= 2.).all()
    initial = np.zeros((1, 4), dtype=np.float32)
    optimistic = np.array([[.2, 0, 0, 0]], dtype=np.float32)
    target[0, 0] = [.2, 0., 0., 1., 0., 0., 0.]
    # Isolate the checkpoint fallback from the optimizer: both attempted
    # seeds stall. The better feasible saved command must win.
    monkeypatch.setattr(solver, "_solve", lambda target, seed, fixed: seed)
    np.testing.assert_array_equal(solver.solve(target, initial, warm_start=optimistic), optimistic)
    np.testing.assert_array_equal(solver.solve(target, optimistic, warm_start=initial), optimistic)


@pytest.mark.slow
@pytest.mark.parametrize("impl", [MinkIK, PyRokiIK])
def test_fr3_tracking_on_reference(impl):
    path = Path.home() / ".cache/unienv_sim/corpus/mujoco_menagerie/franka_fr3/fr3.xml"
    if not path.is_file():
        pytest.skip("Menagerie corpus not cached")
    pytest.importorskip("mujoco")
    pytest.importorskip(impl.name)
    asset = Asset.load(path)
    start = [0., -.25, .1, -1.8, -.15, 1.65, -.78]
    scene = SceneSpec(.02, robots=[RobotSpec("arm", asset, initial_joint_positions=dict(
        zip((j.name for j in asset.ir.movable_joints), start)))])
    results = track_reference_trajectories(make_world(scene, physics="reference", num_envs=2), "arm",
                                           "attachment_site", solver=impl(), position_tol=.0002, rotation_tol=.001)
    assert len(results) == 3

    # Wind joint 7 onto its lower stop; the local shortest-arc update prefers
    # moving past it. Only the second row needs the alternate home seed.
    ir = asset.ir
    joints = tuple(j.name for j in ir.movable_joints)
    solver = impl()
    solver.setup(ir, ("attachment_site",), joints)
    model = solver.model
    seed = np.tile(model.home.astype(np.float32), (2, 1))
    seed[1, -1] = model.lo[-1]
    reachable = seed.copy()
    reachable[1] = model.home
    reachable[1, -1] = 2.
    root = np.tile([0., 0., 0., 1., 0., 0., 0.], (2, 1)).astype(np.float32)
    frame = next(frame for frame in ir.frames if frame.name == "attachment_site")
    body = [link.name for link in ir.links].index(frame.link)
    target = compose_pose(body_poses_from_joints(ir, root, reachable)[:, body:body + 1], model.offsets)
    actual = solver.solve(target, seed)
    np.testing.assert_array_equal(solver.home_retry_rows, [False, True])
    pos, rot = model.errors(target, actual, seed)
    assert np.max(pos) < 1e-5 and np.max(rot) < 1e-4
    assert actual[1, -1] > 1.9


@pytest.mark.parametrize("impl", [MinkIK, PyRokiIK])
def test_live_floating_ancestor_and_rank_deficient_jacobian(impl):
    pytest.importorskip(impl.name)
    ir = AssetIR("mobile", "root", tuple(Link(link) for link in ("root", "platform", "one", "tcp")),
                 (Joint("free", "floating", "root", "platform", origin=Pose((.1, 0, .3))),
                  Joint("j1", "revolute", "platform", "one", limits=JointLimits(-.8, .8)),
                  Joint("j2", "revolute", "one", "tcp", limits=JointLimits(-.8, .8))))
    solver = impl()
    solver.setup(ir, ["tcp"], ["j1", "j2"])
    root = np.tile((0., 0., 0., 1., 0., 0., 0.), (2, 1))
    # Both coaxial hinges share an axis and an origin, making their Jacobian columns identical.
    coords = np.array([[.3, .1, .2, .5, .5, .5, .5, .09, .24],
                       [.1, .4, .7, .5, -.5, -.5, -.5, .21, -.38]], dtype=np.float32)
    target = body_poses_from_joints(ir, root, coords)[:, -1:]
    solved = solver.solve(target, np.zeros((2, 2), dtype=np.float32), joint_pos=coords)
    np.testing.assert_allclose(solved.sum(axis=1), coords[:, -2:].sum(axis=1), atol=1e-5)
    assert (np.abs(solved) <= .8).all()


def test_gripper_position_servo_on_equality_follower():
    pytest.importorskip("mink")
    model = contract_arm()
    model = replace(model, links=(*model.links, Link("passive")),
                    joints=(*model.joints, Joint("passive", "prismatic", "tcp", "passive",
                                                 limits=JointLimits(0., .08))),
                    couplings=(JointCoupling(follower="q6", leader="passive"),))
    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(model))])
    world = make_world(scene, physics="reference")
    ctrl = EEFPoseController(world, "eef", "arm", "tcp", solver="portable", gripper_joints=("q6",))
    env = make_env(world, [ctrl], render_mode=None)
    try:
        env.reset()
        env.step(np.array([[0., 0., 0., 0., 0., 0., .12]], dtype=np.float32))
        np.testing.assert_allclose(world.state()["arm"][f.JOINT_POS][0, -2:], [.06, .06], atol=1e-6)
    finally:
        env.close()


@pytest.mark.parametrize("n, dependency", [(1, "mink"), (2, "pyroki")])
def test_portable_requires_the_solver_for_its_world_size(monkeypatch, n, dependency):
    import sys
    from unienv_sim import IKUnavailableError

    monkeypatch.setitem(sys.modules, dependency, None)
    with pytest.raises(IKUnavailableError, match=rf"(?i){dependency}.*unienv-sim\[ik\]"):
        PortableIK().setup(contract_arm(), ["tcp"], ["q0"], num_envs=n)


def test_injected_solver_receives_current_q_and_controller_clamps_its_output():
    class Overshoot:
        def setup(self, ir, links, joints):
            assert links == ("tcp",) and joints == ("q0",)

        def solve(self, target, q_init, mask=None):
            np.testing.assert_allclose(q_init, [[.07]], atol=1e-7)
            return q_init + 1

    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(contract_arm()),
                                            initial_joint_positions={"q0": .07})])
    world = make_world(scene, physics="reference")
    ctrl = EEFPoseController(world, "eef", "arm", "tcp", joints=["q0"], solver=Overshoot())
    env = make_env(world, [ctrl], render_mode=None)
    try:
        env.reset()
        assert ctrl.action_space.metadata["solver"] == "Overshoot"
        env.step(np.zeros((1, 6), np.float32))
        assert world.state()["arm"][f.JOINT_POS][0, 0] == pytest.approx(.5)
        assert ctrl.get_info()["unreachable"][0]
    finally:
        env.close()


def test_same_named_l1_controller_coordinates_must_match():
    pytest.importorskip("mink")
    scene = SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(contract_arm()))])
    worlds = [make_world(scene, physics="reference") for _ in range(2)]
    envs = [make_env(world, [EEFPoseController(world, "eef", "arm", "tcp", joints=names,
                        solver=MinkIK())], render_mode=None)
            for world, names in zip(worlds, (["q0", "q1"], ["q0", "q2"]))]
    try:
        for env in envs:
            env.reset()
        result = check_compatible(worlds[0].state_space, worlds[1].state_space)
        assert not result.ok and result.mismatches[0].key == "arm.controller.eef"
    finally:
        for env in envs:
            env.close()


def test_declared_native_solver_receives_clipped_gripper_command():
    class NativeIK:
        uses_gripper_command = True
        uses_joint_context = False

        def __init__(self, world, controller):
            self.arguments = []

        def setup(self, ir, links, joints):
            pass

        def solve(self, target, q_init, mask=None, *, gripper_command=None):
            self.arguments.append(gripper_command.copy())
            return q_init

    class NativeController(EEFPoseController):
        native_solver_factory = NativeIK

    world = make_world(SceneSpec(.02, robots=[RobotSpec("arm", MemoryAsset(_branches()))]), physics="reference")
    ctrl = NativeController(world, "eef", "arm", "left_tcp", joints=("left",),
                            gripper_joints=("finger",), solver="native")
    env = make_env(world, [ctrl], render_mode=None)
    try:
        env.reset()
        env.step(np.asarray([[0., 0., 0., 0., 0., 0., 1.]], np.float32))
        grip, = ctrl.solver.arguments
        np.testing.assert_allclose(grip, [[.08]])
        np.testing.assert_allclose(world.state()["arm"][f.JOINT_POS][0, -1], .08)
    finally:
        env.close()


@pytest.fixture
def lifted_arm():
    return AssetIR("lifted", "root", tuple(Link(name) for name in ("root", "one", "two", "tcp")),
                   (Joint("stage1", "prismatic", "root", "one", axis=(0, 0, 1)),
                    Joint("stage2", "prismatic", "one", "two", axis=(0, 0, 1)),
                    Joint("arm", "prismatic", "two", "tcp", axis=(1, 0, 0))),
                   couplings=(JointCoupling("stage2", "stage1"),))


def test_ik_frozen_coupled_ancestors_use_live_positions(lifted_arm):
    from unienv_sim.controllers.ik_model import IKModel

    model = IKModel(lifted_arm, ["tcp"], ["arm"])
    fixed = np.array([[0., 0., 0.], [.21, .21, 0.]])
    np.testing.assert_allclose(model.frozen_poses(fixed)[..., 2], fixed[:, :2])
    target = np.array([[[.3, 0., 0., 1., 0., 0., 0.]], [[.3, 0., .42, 1., 0., 0., 0.]]])
    pos, rot = model.errors(target, np.full((2, 1), .3), fixed)
    np.testing.assert_allclose(pos, 0., atol=1e-7)
    np.testing.assert_allclose(rot, 0., atol=1e-7)


@pytest.mark.parametrize("controlled", ["stage1", "stage2"])
def test_ik_cannot_control_either_coupled_joint(lifted_arm, controlled):
    from unienv_sim.controllers.ik_model import IKModel

    with pytest.raises(ValueError, match="couplings"):
        IKModel(lifted_arm, ["tcp"], [controlled, "arm"])
