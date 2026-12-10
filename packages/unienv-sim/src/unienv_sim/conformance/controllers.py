"""Backend-independent EEF conformance cases and trajectory/solve metrics.

Pass a fresh physics world to ``track_reference_trajectories`` or a world factory to
``check_controller_contract``. Neither function requires a particular simulator or solver.
"""
from dataclasses import dataclass
from time import perf_counter

import numpy as np

from unienv_sim.assets.ir import Actuator, AssetIR, Inertial, Joint, JointLimits, Link
from unienv_sim.controllers import EEFPoseController
from unienv_sim.scene.spec import Pose, RobotSpec, SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose, relative_pose
from unienv_sim.world.make import make_env


@dataclass(frozen=True)
class TrackingResult:
    rms_position_m: float
    max_position_m: float
    rms_rotation_rad: float
    max_rotation_rad: float
    mean_step_ms: float


def errors(actual, target):
    """Position norm and sign-invariant SO(3) geodesic angle per environment and link."""
    delta = relative_pose(target, actual)
    return (np.linalg.norm(delta[..., :3], axis=-1),
            2 * np.arctan2(np.linalg.norm(delta[..., 4:], axis=-1), np.abs(delta[..., 3])))


def _axis_quat(v):
    angle = np.linalg.norm(v)
    return np.r_[np.cos(angle / 2), 0.5 * np.sinc(angle / (2 * np.pi)) * np.asarray(v)]


def _poses(world, entity, links):
    state = world.state()
    bodies = world.index[entity].body_names
    frames = {f.name: f for f in world.asset_ir(entity).frames}
    by_name = world.backend.to_numpy(world.body_poses(entity, state))
    root = world.backend.to_numpy(state[entity][f.ROOT_POSE])
    poses = []
    for name in links:
        if name in bodies:
            poses.append(by_name[:, bodies.index(name)])
        else:
            frame = frames[name]
            offset = np.asarray((*frame.origin.position, *frame.origin.quat))
            poses.append(compose_pose(by_name[:, bodies.index(frame.link)], offset))
    return relative_pose(root[:, None], np.stack(poses, axis=1))


def track_reference_trajectories(world, entity, links, *, joints=None, solver=None, samples=36,
                                 radius=0.025, sweep_rad=0.30, settle_steps=1,
                                 position_tol=0.001, rotation_tol=0.01):
    """Track a closed circle, line and orientation sweep from the scene's initial pose.

    Uses batched base-frame absolute wxyz poses, with the same offset applied to every requested TCP.
    Reset each path to the scene's initial configuration. Set ``settle_steps`` and tolerances for
    dynamic backends. Set tolerances to ``None`` to collect metrics without asserting the bounds.
    The function owns and closes the environment; ``mean_step_ms`` excludes each path's first point.
    """
    if samples < 2 or settle_steps < 1:
        raise ValueError("Tracking needs at least two samples and one settle step")
    links = (links,) if isinstance(links, str) else tuple(links)
    ctrl = EEFPoseController(world, "eef", entity, links, joints, mode="absolute", frame="base",
                             rotation="quat_wxyz", solver=solver)
    env = make_env(world, [ctrl], render_mode=None)
    results = {}
    try:
        for path in ("circle", "line", "orientation_sweep"):
            env.reset()
            start = _poses(world, entity, links)
            pos, rot, elapsed = [], [], []
            for t in np.linspace(0, 1, samples):
                target = start.copy()
                if path == "circle":
                    a = 2 * np.pi * t
                    target[..., :3] += radius * np.array([np.sin(a), 1 - np.cos(a), 0.])
                elif path == "line":
                    target[..., :3] += t * radius * np.array([1., 0., -1.])
                else:
                    turn = np.r_[np.zeros(3), _axis_quat((0., sweep_rad * t, 0.))]
                    target[..., 3:] = compose_pose(turn, start)[..., 3:]
                action = world.backend.asarray(target.reshape(len(start), -1), device=world.device,
                                              dtype=ctrl.action_space.dtype)
                clock = perf_counter()
                for _ in range(settle_steps):
                    env.step(action)
                elapsed.append((perf_counter() - clock) * 1e3 / settle_steps)
                p, r = errors(_poses(world, entity, links), target)
                pos.append(p)
                rot.append(r)
            results[path] = TrackingResult(float(np.sqrt(np.mean(np.square(pos)))), float(np.max(pos)),
                                           float(np.sqrt(np.mean(np.square(rot)))), float(np.max(rot)),
                                           float(np.mean(elapsed[1:])))
    finally:
        env.close()
    for path, result in results.items():
        if position_tol is not None and result.max_position_m > position_tol:
            raise AssertionError(f"{path} max position error {result.max_position_m:.6g} m > {position_tol:g} m")
        if rotation_tol is not None and result.max_rotation_rad > rotation_tol:
            raise AssertionError(f"{path} max rotation error {result.max_rotation_rad:.6g} rad > {rotation_tol:g} rad")
    return results


def contract_arm():
    """A reachable six-axis TCP plus gripper, with a deliberately scrambled actuator order."""
    links = ("base", "x", "y", "z", "roll", "pitch", "tcp", "finger")
    joints = tuple(Joint(f"q{i}", "prismatic" if i < 3 or i == 6 else "revolute", parent, child,
                         axis=tuple(np.eye(3)[i % 3]), limits=JointLimits(-0.5, 0.5) if i < 3 else
                         (JointLimits(0., .08) if i == 6 else JointLimits(-2., 2.)))
                   for i, (parent, child) in enumerate(zip(links, links[1:])))
    acts = tuple(Actuator(f"a{i}", f"q{i}", "position", kp=1000., kd=30.,
                          ctrl_range=(0, .06) if i == 6 else None)
                 for i in (5, 2, 6, 0, 1, 4, 3))
    bodies = tuple(Link(name, Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.))) for name in links)
    return AssetIR("controller_contract_arm", links[0], bodies, joints, actuators=acts)


def check_controller_contract(world_factory, asset_from_ir, *, solver_factory=None):
    """Check all mode/frame/rotation combinations, fresh-state deltas, limits and gripper semantics.

    ``world_factory(scene)`` builds a fresh SimWorld per case; ``asset_from_ir`` materializes the
    authored fixture for that backend. ``solver_factory()`` can select a solver per case (omit to
    exercise backend-default dispatch). Check commanded FK, not dynamics, without advancing physics.
    """
    ir = contract_arm()
    scene = SceneSpec(.02, robots=[RobotSpec("arm", asset_from_ir(ir),
                           base_pose=Pose((.9, -.3, .7), tuple(_axis_quat((0., 0., 1.1)))),
                           initial_joint_positions={"q3": .25, "q4": -.15})])
    case_errors = {}
    for mode in ("absolute", "delta"):
        for frame in ("base", "world"):
            for rotation in ("quat_wxyz", "axis_angle"):
                world = world_factory(scene)
                node = EEFPoseController(world, "eef", "arm", "tcp", mode=mode, frame=frame,
                                         rotation=rotation, solver=None if solver_factory is None else solver_factory(),
                                         gripper_joints=("q6",), max_joint_speed=100.)
                env = make_env(world, [node], render_mode=None)
                try:
                    env.reset()
                    to_np = world.backend.to_numpy
                    state = world.state()["arm"]
                    q = to_np(state[f.JOINT_POS]).copy()
                    root = to_np(state[f.ROOT_POSE])
                    basis = root if frame == "world" else np.broadcast_to([0, 0, 0, 1, 0, 0, 0], root.shape)
                    actual_ir = world.asset_ir("arm")
                    tcp_id = [link.name for link in actual_ir.links].index("tcp")
                    current = body_poses_from_joints(actual_ir, basis, q)[:, tcp_id]
                    direction = np.array([.04, -.02, .03])
                    turn = np.array([.08, -.05, .16])
                    dq = _axis_quat(turn)
                    if mode == "delta":
                        expected = compose_pose(np.r_[np.zeros(3), dq], current)
                        expected[:, :3] = current[:, :3] + direction
                        command = np.r_[direction, dq if rotation == "quat_wxyz" else turn, .03]
                        command = np.broadcast_to(command, (len(q), len(command)))
                    else:
                        # A small absolute rotation (relative to the action frame, not to current TCP).
                        expected = np.c_[current[:, :3] + direction, np.tile(dq, (len(q), 1))]
                        rot = dq if rotation == "quat_wxyz" else turn
                        command = np.c_[expected[:, :3], np.tile(rot, (len(q), 1)), np.full(len(q), .03)]
                    meta = node.action_space.metadata
                    for key, value in {"control": "eef_pose", "mode": mode, "frame": frame, "rotation": rotation}.items():
                        assert meta[key] == value, f"Incorrect EEF action metadata {key}"
                    assert meta.get("solver") and len(meta["names"]) == len(meta["units"]) == command.shape[1]
                    target_ids = {a.joint: i for i, a in enumerate(actual_ir.actuators) if a.kind == "position"}
                    q_ids = [target_ids[j.name] for j in actual_ir.movable_joints]

                    def issue(action):
                        node.set_next_action(world.backend.asarray(action, device=world.device))
                        node.pre_environment_step(scene.control_dt)
                        return to_np(world.state()["arm"][f.ACTUATOR_TARGET_POS])[:, q_ids]

                    cmd = issue(command)
                    np.testing.assert_allclose(cmd[:, -1], .03, atol=2e-5)
                    achieved = body_poses_from_joints(actual_ir, basis, cmd)[:, tcp_id]
                    error = errors(achieved, expected)
                    assert np.max(error[0]) < 5e-4 and np.max(error[1]) < 4e-3, (mode, frame, rotation, error)
                    # The integrator hasn't stepped: repeating the delta must not accumulate targets.
                    np.testing.assert_allclose(issue(command), cmd, atol=2e-4)
                    np.testing.assert_array_equal(to_np(world.state()["arm"][f.JOINT_POS]), q)
                    clipped = command.copy()
                    clipped[:, 0] += 5.
                    clipped[:, -1] = .14
                    limited = issue(clipped)
                    assert np.all(np.abs(limited[:, :3]) <= .500001)
                    assert np.all(np.any(np.isclose(np.abs(limited[:, :3]), .5, atol=2e-4), axis=1))
                    np.testing.assert_allclose(limited[:, -1], .06, atol=2e-5)
                    assert to_np(node.get_info()["unreachable"]).all()
                    case_errors[mode, frame, rotation] = tuple(float(np.max(x)) for x in error)
                finally:
                    env.close()
    return case_errors


def benchmark_solver(solver, target_sequence, q_seed, *, batches=(1, 64, 1024, 4096), forward=None):
    """Mean synchronized solve ms for previous-step seeds vs fixed reset seed; excludes JIT compile.

    ``solver`` is set up already, ``target_sequence`` is (T, L, 7), and ``q_seed`` is (J,).
    Replicate a trajectory across all rows for throughput comparisons independent of the backend.
    ``forward`` optionally computes TCP poses for max error, outside the timed section.
    """
    results = {}
    for n in batches:
        reset = np.repeat(np.asarray(q_seed)[None], n, axis=0)
        seed = reset
        target = np.repeat(target_sequence[0][None], n, axis=0)
        clock = perf_counter()
        solver.solve(target, seed)
        compile_ms = (perf_counter() - clock) * 1e3
        timings = {}
        for warm in (False, True):
            times, pos, rot = [], [], []
            group = "warm" if warm else "cold"
            for point in target_sequence:
                target = np.repeat(point[None], n, axis=0)
                clock = perf_counter()
                result = np.asarray(solver.solve(target, seed if warm else reset))
                times.append((perf_counter() - clock) * 1e3)
                seed = result
                if forward is not None:
                    p, r = errors(forward(result), target)
                    pos.append(p.max())
                    rot.append(r.max())
            timings[f"{group}_ms"] = float(np.mean(times))
            if forward is not None:
                timings[f"{group}_max_position_m"] = float(max(pos))
                timings[f"{group}_max_rotation_rad"] = float(max(rot))
            seed = reset
        results[n] = dict(first_call_ms=compile_ms, **timings)
    return results
