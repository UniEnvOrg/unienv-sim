"""Optional CUDA motion planning for a built simulator world."""
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ..remote.launch import by_backend
from ..state._arrays import to_numpy
from ..state.kinematics import relative_pose
from ._scene import PlanningScene

__all__ = ["CuRoboPlanner", "JointTrajectory"]


@dataclass(frozen=True)
class JointTrajectory:
    """Absolute joint positions [environment, time, joint]; only [:length] is valid."""

    position: np.ndarray
    length: np.ndarray
    success: np.ndarray
    dt: float
    joint_names: tuple[str, ...]
    metadata: dict


class CuRoboPlanner:
    """Build a CUDA planner for one fixed-base robot from the frozen scene.

    One caller owns the planner. Reuse it across steps and close it with the
    context manager. Recreate it after a full environment reload.
    """

    def __init__(self, world, robot, tool, *, device="cuda:0", host=None, sphere_spacing=.05, cuda_graph=True):
        self._engine = None
        if not world.scene_frozen or not world.is_built:
            raise ValueError("Build the world before opening a cuRobo planner")
        if not np.isfinite(sphere_spacing) or sphere_spacing <= 0:
            raise ValueError("sphere_spacing must be finite and positive")
        with TemporaryDirectory(prefix="unienv-plan-source-") as folder:
            self._scene = PlanningScene(world, robot, tool, Path(folder), sphere_spacing)
        self._sample = world.scene_sample_token
        self.world = world
        self.joint_names = self._scene.names
        cfg = by_backend("curobo", host)
        if cfg is None:
            from ._curobo import Engine

            engine = Engine(self._scene.document, device=device, cuda_graph=cuda_graph)
        else:
            from ._remote import RemoteEngine

            engine = RemoteEngine(cfg, self._scene.document, device=device, cuda_graph=cuda_graph)
        self._engine = engine

    def _require_open(self):
        if self._engine is None:
            raise RuntimeError("The cuRobo planner is closed")
        return self._engine

    def _solve(self, mode, target, frame):
        engine = self._require_open()
        if not self.world.is_built or self.world.scene_sample_token is not self._sample:
            raise RuntimeError("Reopen the cuRobo planner after a full world reload")
        scene, n = self._scene, self.world.batch_size
        if frame not in {"world", "base", "joint"}:
            raise ValueError("Goal frame must be 'world', 'base', or 'joint'")
        width = len(self.joint_names) if frame == "joint" else 7
        target = np.asarray(to_numpy(target, backend=self.world.backend) if hasattr(target, "shape") and
                            not isinstance(target, np.ndarray) else target, dtype=np.float32)
        if target.shape == (width,):
            target = np.broadcast_to(target, (n, width)).copy()
        if target.shape != (n, width) or not np.isfinite(target).all():
            raise ValueError(f"Goal must be finite with shape ({width},) or ({n}, {width})")
        position, velocity, root, poses = scene.snapshot()
        if not all(np.isfinite(x).all() for x in (position, velocity, root, poses)):
            raise ValueError("Planning requires finite joint, base and collision state")
        if frame == "joint":
            if np.any((target < scene.lower) | (target > scene.upper)):
                raise ValueError("Joint goal is outside the canonical joint limits")
        else:
            norms = np.linalg.norm(target[:, 3:], axis=1, keepdims=True)
            if np.any(np.abs(norms - 1.) > 1e-3):
                raise ValueError("Pose goals require unit wxyz quaternions")
            target = target.copy()
            target[:, 3:] /= norms
            if frame == "world":
                target = relative_pose(root, target)
        result = engine.solve(mode, np.ascontiguousarray(target), position, velocity, poses, frame=frame)
        path = result["position"]
        length, success = result["length"].copy(), result["success"].copy()
        if path.ndim != 3 or path.shape[::2] != (n, len(self.joint_names)):
            raise RuntimeError(f"cuRobo returned an unexpected trajectory shape: {path.shape}")
        valid = np.arange(path.shape[1]) < length[:, None]
        unsafe = (~np.isfinite(path) | (path < scene.lower - 1e-5) | (path > scene.upper + 1e-5)).any(axis=-1)
        success &= (length > 0) & (length <= path.shape[1]) & ~(valid & unsafe).any(axis=1)
        length[~success] = 0
        path = np.clip(path[:, :int(length.max(initial=0))], scene.lower, scene.upper)
        path[np.arange(path.shape[1]) >= length[:, None]] = np.nan
        metadata = dict(control="joint", mode="absolute", target="position", normalized=False,
                        names=self.joint_names, units=scene.units, axes=("environment", "time", "joint"),
                        sample_period=result["dt"], planner="curobo", method=mode, goal_frame=frame)
        return JointTrajectory(path, length, success, result["dt"], self.joint_names, metadata)

    def plan(self, target, *, frame="world"):
        """Plan a collision-aware trajectory to a tool pose or canonical joint goal."""
        return self._solve("plan", target, frame)

    def mpc(self, target, *, frame="world"):
        """Replan a short receding horizon. Success means feasible, not goal reached."""
        return self._solve("mpc", target, frame)

    def reset_mpc(self):
        """Discard warm-start state, e.g. after an episode reset."""
        self._require_open().reset_mpc()

    def close(self):
        engine, self._engine = self._engine, None
        if engine is not None:
            engine.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
