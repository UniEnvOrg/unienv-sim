"""Pinned cuRobo integration; imports CUDA only when a planner is opened."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def _numpy(value):
    return value.detach().cpu().numpy().copy()


class Engine:
    def __init__(self, document, *, device="cuda:0", cuda_graph=True):
        try:
            import curobo
            import torch
            import yaml
            from curobo._src.types.robot import RobotCfg
            from curobo.types import DeviceCfg
        except ImportError as exc:
            raise RuntimeError("cuRobo 0.9.0 with its CUDA dependencies is required; see the planning guide") from exc
        if curobo.__version__.split('+')[0] != "0.9.0":
            raise RuntimeError(f"Expected cuRobo 0.9.0, got {curobo.__version__}")
        self.device = torch.device(device)
        if self.device.type != "cuda" or not torch.cuda.is_available():
            raise RuntimeError("cuRobo planning requires an available NVIDIA CUDA device")
        if self.device.index is not None and self.device.index >= torch.cuda.device_count():
            raise ValueError(f"No CUDA device {device}")
        self.device_cfg = DeviceCfg(self.device)
        self.batch, self.names, self.tool = document["batch"], document["names"], document["tool"]
        self.control_dt, self.cuda_graph = document["control_dt"], cuda_graph
        self.velocity_limit = np.asarray(document["velocity"], dtype=np.float32)
        self.obstacles = document["obstacles"]
        self._tmp = TemporaryDirectory(prefix="unienv-plan-")
        self._planner = self._mpc = None
        self._mpc_goal = None
        self._positions = {"plan": None, "mpc": None}
        try:
            folder = Path(self._tmp.name)
            urdf = folder / "robot.urdf"
            urdf.write_text(document["urdf"], encoding="utf-8")
            spheres = folder / "spheres.yml"
            spheres.write_text(yaml.safe_dump({"collision_spheres": document["spheres"]}), encoding="utf-8")
            from collections import Counter

            counts = dict(Counter(kind for kind, _ in self.obstacles))
            self._shared = dict(
                max_batch_size=self.batch, multi_env=self.batch > 1, device_cfg=self.device_cfg,
                use_cuda_graph=cuda_graph, collision_cache=counts or {"cuboid": 1},
            )
            with torch.cuda.device(self.device):
                self._robot = RobotCfg.create({"kinematics": dict(
                    base_link=document["root"], tool_frames=[self.tool], urdf_path=str(urdf),
                    collision_link_names=list(document["spheres"]), collision_spheres=yaml.safe_load(spheres.read_text())["collision_spheres"], self_collision_buffer={},
                    self_collision_ignore=document["ignore"], cspace=dict(joint_names=self.names,
                        default_joint_position=document["default"], cspace_distance_weight=[1.] * len(self.names),
                        null_space_weight=[1.] * len(self.names), max_acceleration=12., max_jerk=150.))},
                    device_cfg=self.device_cfg, num_envs=self.batch)
        except BaseException:
            self.close()
            raise

    def _state(self, position, velocity=None):
        import torch
        from curobo.types import JointState

        p = torch.as_tensor(position, device=self.device, dtype=torch.float32)
        state = JointState.from_position(p, joint_names=list(self.names))
        if velocity is not None:
            state.velocity = torch.as_tensor(velocity, device=self.device, dtype=p.dtype)
        return state

    def _goal(self, goal):
        import torch
        from curobo.types import GoalToolPose

        goal = torch.as_tensor(goal, device=self.device, dtype=torch.float32)
        return GoalToolPose([self.tool], goal[:, None, None, None, :3].contiguous(),
                            goal[:, None, None, None, 3:].contiguous())

    def _sync(self, solver, mode, poses):
        from curobo.scene import Scene
        from curobo.types import Pose

        previous = self._positions[mode]
        if previous is None:
            for row in range(self.batch):
                scene = {}
                for i, (kind, payload) in enumerate(self.obstacles):
                    scene.setdefault(kind, {})[payload["name"]] = {k: v for k, v in payload.items() if k != "name"}
                    scene[kind][payload["name"]]["pose"] = poses[row, i].tolist()
                solver.scene_collision_checker.load_collision_model(Scene.create(scene), row)
        elif self.obstacles:
            changed = np.any(poses != previous, axis=-1)
            for row, col in zip(*changed.nonzero()):
                solver.scene_collision_checker.update_obstacle_pose(
                    self.obstacles[col][1]["name"], Pose.from_list(poses[row, col].tolist(), self.device_cfg), int(row))
            if changed.any() and mode == "plan" and solver.graph_planner is not None:
                solver.graph_planner.reset_buffer()
        self._positions[mode] = poses.copy()

    def solve(self, mode, target, position, velocity, poses, *, frame):
        import torch

        if mode not in {"plan", "mpc"} or frame not in {"world", "base", "joint"}:
            raise ValueError("Unknown cuRobo operation or goal frame")
        joint = (self.batch, len(self.names))
        for name, array, shape in (("position", position, joint), ("velocity", velocity, joint),
                                   ("goal", target, joint if frame == "joint" else (self.batch, 7)),
                                   ("obstacles", poses, (self.batch, len(self.obstacles), 7))):
            if not isinstance(array, np.ndarray) or array.shape != shape or not np.isfinite(array).all():
                raise ValueError(f"Malformed cuRobo {name}; expected finite array with shape {shape}")
        with torch.cuda.device(self.device), torch.enable_grad():
            start = self._state(position, velocity)
            if mode == "mpc":
                return self._solve_mpc(start, target, poses, frame)
            return self._plan(start, target, poses, frame)

    def _plan(self, start, target, poses, frame):
        from curobo.batch_motion_planner import BatchMotionPlanner, MotionPlannerCfg

        if self._planner is None:
            self._planner = BatchMotionPlanner(MotionPlannerCfg.create(
                robot=self._robot, **self._shared, graph_planner_algorithm="rrt",
                interpolation_dt=self.control_dt, interpolation_buffer_size=1024,
                num_ik_seeds=16, num_trajopt_seeds=2))
            if list(self._planner.joint_names) != self.names:
                raise ValueError("cuRobo active joints disagree with canonical IR order")
        solver = self._planner
        self._sync(solver, "plan", poses)
        result = (solver.plan_cspace(self._state(target), start) if frame == "joint"
                  else solver.plan_pose(self._goal(target), start))
        if result is None:
            return dict(position=np.empty((self.batch, 0, len(self.names)), np.float32),
                        length=np.zeros(self.batch, np.int32), success=np.zeros(self.batch, bool), dt=self.control_dt)
        success = _numpy(result.success).reshape(self.batch, -1)
        sel = success.argmax(axis=1)
        rows = np.arange(self.batch)
        start_traj = result.interpolated_trajectory.position
        length = _numpy(result.interpolated_last_tstep).reshape(self.batch, -1)[rows, sel].astype(np.int32)
        passed = success.any(axis=1)
        length[~passed] = 0
        path = _numpy(start_traj)[rows, sel] if start_traj.ndim == 4 else _numpy(start_traj)
        return dict(position=path[:, :int(length.max(initial=0))].copy(), length=length, success=passed, dt=self.control_dt)

    def _solve_mpc(self, start, target, poses, frame):
        import torch
        from curobo.model_predictive_control import (
            ModelPredictiveControl,
            ModelPredictiveControlCfg,
        )

        first = self._mpc is None
        knot_dt = self.control_dt
        if first:
            self._mpc = ModelPredictiveControl(ModelPredictiveControlCfg.create(
                robot=self._robot, **self._shared, optimization_dt=knot_dt,
                scene_model=[{} for _ in range(self.batch)],
                num_seeds=1, squared_l2_regularization_weight=[.01, .1, .01, 0., 0.],
                num_control_points=12,
                warm_start_optimization_num_iters=100, cold_start_optimization_num_iters=200))
            if list(self._mpc.joint_names) != self.names:
                raise ValueError("cuRobo MPC active joints disagree with canonical IR order")
        solver = self._mpc
        # cuRobo's update_current_state otherwise fills dt with a one-row
        # tensor. The B-spline kernels index dt by the batch problem index.
        start.dt = torch.full((self.batch,), knot_dt, device=start.device, dtype=start.dtype)
        self._sync(solver, "mpc", poses)
        if first:
            solver.setup(start)
        joint_goal = self._state(target) if frame == "joint" else None
        if joint_goal is not None:
            joint_goal.dt = start.dt
        if self._mpc_goal is None or self._mpc_goal[0] != frame or not np.array_equal(self._mpc_goal[1], target):
            goal = (solver.compute_kinematics(joint_goal).tool_poses.as_goal([self.tool])
                    if joint_goal is not None else self._goal(target))
            # The standalone MPC IK has a one-row limit in 0.9.0. Track the TCP
            # directly, or supply the caller's already-known joint goal explicitly.
            solver.update_goal_tool_poses(goal, run_ik=False)
            if joint_goal is not None:
                solver.update_goal_state(joint_goal)
                solver.disable_tool_pose_tracking()
                solver.enable_joint_position_tracking()
                solver.update_current_state(start)
                solver.update_seed_trajectory_from_goal_state(joint_goal)
            else:
                solver.enable_tool_pose_tracking()
            self._mpc_goal = frame, target.copy()
        result = solver.optimize_action_sequence(start)
        # The first knot is preceded by boundary samples. Return the last
        # sample of the solver's command window for one knot-period command.
        path = _numpy(result.action_sequence.position[:, -1:])
        # Reject commands that exceed the IR speed bound when replayed at the
        # control rate, regardless of derivative values in the solver rollout.
        reachable = (np.abs(path[:, 0] - _numpy(start.position)) <= self.velocity_limit * self.control_dt + 1e-5).all(axis=-1)
        feasible = _numpy(result.success).reshape(self.batch, -1).all(axis=1) & reachable
        return dict(position=path, length=np.where(feasible, path.shape[1], 0).astype(np.int32),
                    success=feasible, dt=self.control_dt)

    def reset_mpc(self):
        if self._mpc is not None:
            self._mpc.destroy()
            self._mpc = None
            self._positions["mpc"] = None
            self._mpc_goal = None

    def close(self):
        try:
            self.reset_mpc()
            if self._planner is not None:
                self._planner.destroy()
                self._planner = None
        finally:
            self._tmp.cleanup()
