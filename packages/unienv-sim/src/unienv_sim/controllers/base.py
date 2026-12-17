"""The standard end-effector controller.

Action: an end-effector target per controlled link: absolute or delta, position + orientation, in the
"base" or "world" frame (action metadata: control="eef_pose", mode, frame, rotation). The controller
turns it into joint targets each control step.

Definition every implementation must meet (checked by the controller conformance tests by tracking
reference trajectories): ``delta`` is relative to the *current* link pose (not the previous target);
orientation deltas are composed on the left in ``frame``; targets outside the reachable or
joint-limit range are projected onto feasible joint configurations (locally minimizing pose error
for iterative IK). The output is position targets for the arm joints in canonical order.

``solver``: ``"native"`` (the backend's built-in controller, where registered), ``"portable"``
(the backend-independent bounded solver), or a ``Solver`` instance. The default is portable for
Genesis, the Isaac family, and backends without a native override. The solver actually used is
recorded in the action metadata.
"""

from __future__ import annotations

from math import isfinite
from typing import (
    Any,
    Literal,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    Union,
    runtime_checkable,
)

from unienv_interface.space.space_utils.metadata_utils import action_metadata, metadata

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES, Frame

from ..nodes._target_rate import bind_max_joint_speed, limit_target
from ..nodes.generic import GenericNode
from ..nodes.latency import issue_targets
from ..state import fields as f
from ..state.kinematics import body_poses_from_joints, compose_pose, relative_pose
from ..state.layout import joint_slices, joint_units
from ..world.sim_world import SimWorld
from .ik import PortableIK
from .ik_model import link_paths, pose_errors, position_limits


@runtime_checkable
class Solver(Protocol):
    """A batched IK solver built from the asset IR (so its kinematics match the simulator's)."""

    def setup(self, ir: Any, links: Sequence[str | Frame], joints: Sequence[str]) -> None: ...

    def solve(self, target_poses: Any, q_init: Any, mask: Any = None, *,
              joint_pos: Any = None, warm_start: Any = None) -> Any:
        """Full-batch targets (N, L, 7), xyz + unit wxyz in base frame, and q_init (N, J).

        Return joint positions in setup's joint order; for a boolean mask, return packed selected rows.
        Solvers that consume the wider joint vector and warm start opt in with ``uses_joint_context``.
        """
        ...


class _ControllerKind(type(GenericNode)):
    def __call__(cls, world, *args, solver=None, impl=None, **kwargs):
        if cls.__dict__.get("_override_kind") and (solver is None or isinstance(solver, str) and solver == "native"):
            _, override = cls._provider(world, impl, kwargs, automatic_fallback=False)
            if override is not cls:
                if solver is None:
                    solver = getattr(override, "_default_solver", "native")
                return override(world, *args, solver=solver, **kwargs)
        return super().__call__(world, *args, solver=solver, impl="generic", **kwargs)


class EEFPoseController(GenericNode, metaclass=_ControllerKind):
    """A flat batched action: xyz + rotation per link, then absolute gripper joint positions.

    Pass a Frame for an explicit link-local target; string lookup is body-first.
    Axis-angle is a rotation vector in radians; quaternions need not be unit but must be nonzero.
    ``info["unreachable"]`` means the returned joint targets miss the pose tolerance, not proof that
    no other IK branch could reach it. Reported errors are per link and evaluated at commanded q.

    ``max_joint_speed`` optionally caps the change from the last commanded joint target per
    control step, in rad/s or m/s. A map caps only the named arm or gripper joints.

    ``home_joint_speed`` opts into a trailing ``joint_home`` action lane. Values
    >= 0.5 command the authored home joints (or reference coordinates if no
    home keyframe exists) rather than the pose, limited to this speed in rad/s
    or m/s and by any ordinary joint rate cap. Grip targets are unaffected.
    """

    _override_kind = "EEFPoseController"
    native_solver_factory = None
    pre_environment_step_priorities = {0}
    after_reset_priorities = {0}

    def __init__(self, world: SimWorld, name: str, entity: str, links: str | Frame | Sequence[str | Frame],
                 joints: Optional[Sequence[str]] = None, *,
                 mode: Literal["absolute", "delta"] = "delta", frame: Literal["base", "world"] = "base",
                 rotation: Literal["quat_wxyz", "axis_angle"] = "axis_angle",
                 solver: Union[Literal["native", "portable"], Solver, None] = None,
                 gripper_joints: Optional[Sequence[str]] = None,
                 max_joint_speed: float | Mapping[str, float] | None = None,
                 home_joint_speed: float | None = None):
        """``solver=None`` uses the default for the selected provider."""
        super().__init__(world, name)
        if (mode not in {"absolute", "delta"} or frame not in {"base", "world"}
                or rotation not in {"quat_wxyz", "axis_angle"}):
            raise ValueError(f"Invalid EEF mode/frame/rotation: {mode!r}/{frame!r}/{rotation!r}")
        if isinstance(solver, str) and solver == "native" and self.native_solver_factory is not None:
            solver = type(self).native_solver_factory(world, self)
        if isinstance(solver, str) and solver != "portable":
            raise ValueError("No native EEFPoseController override is registered" if solver == "native" else
                             f"Unknown EEF solver: {solver!r}")
        if solver is not None and not isinstance(solver, (str, Solver)):
            raise TypeError("Expected a Solver instance, 'native', 'portable', or None")
        self.solver = PortableIK() if solver is None or isinstance(solver, str) else solver
        self.entity = entity
        self.links = (links,) if isinstance(links, (str, Frame)) else tuple(links)
        self.joints = (joints,) if isinstance(joints, str) else (None if joints is None else tuple(joints))
        self.gripper_joints = (gripper_joints,) if isinstance(gripper_joints, str) else tuple(gripper_joints or ())
        self.mode, self.frame, self.rotation = mode, frame, rotation
        self.control_timestep = world.scene.control_dt
        self.max_joint_speed = max_joint_speed
        if home_joint_speed is not None and (not isfinite(home_joint_speed) or home_joint_speed <= 0):
            raise ValueError("home_joint_speed must be finite and positive")
        self.home_joint_speed = home_joint_speed
        self._action = self._info = None

    @classmethod
    def from_asset(cls, world, name, entity, *, controller=None, **overrides):
        """Bind a named package controller; caller kwargs win field by field.

        ``name`` is the node name. ``controller`` selects a different table
        when the node and the declaration should have different names.
        """
        from dataclasses import replace

        from ..assets.asset import Asset

        robot = next((spec for spec in world.scene.robots if spec.name == entity), None)
        if robot is None:
            raise ValueError(f"No robot {entity!r} in the scene")
        asset = robot.asset if isinstance(robot.asset, Asset) else Asset.load(robot.asset)
        selected = name if controller is None else controller
        try:
            row = asset.ir.controllers[selected]
        except KeyError:
            raise ValueError(f"Robot {entity!r} has no controller defaults named {selected!r}") from None
        options = {**row, **overrides}
        options.pop("open_targets", None)
        options.pop("close_targets", None)
        if "links" not in options:
            raise ValueError(f"Controller {selected!r} of {entity!r} has no EEF links")
        if asset.interface is not None:
            body_and_frame_names = {v.name for v in (*asset.ir.links, *asset.ir.frames)}
            frames = {k: replace(v, name=k) for k, v in asset.interface.frames.items() if k not in body_and_frame_names}
            links = options["links"]
            options["links"] = (frames.get(links, links) if isinstance(links, str) else links if isinstance(links, Frame)
                                else tuple(frames.get(link, link) if isinstance(link, str) else link for link in links))
        return cls(world, name, entity, **options)

    def _index(self, values):
        return self._array(values, self.backend.default_index_dtype)

    def after_reload(self, *, priority=0, mask=None):
        ir = self.world.asset_ir(self.entity)
        ancestors, bodies, offsets = link_paths(ir, self.links)
        position_joints = {a.joint for a in ir.actuators if a.command_kind == "position"}
        by_name = {j.name: j for j in ir.movable_joints}
        gripper = self.gripper_joints
        group = self.joints if self.joints is not None else tuple(
            j.name for j in ir.movable_joints if j.name in ancestors & position_joints and j.name not in gripper)
        self._arm = arm = tuple(j for j in by_name if j in group)
        controlled = arm + gripper
        if not arm or set(group) - set(arm) or set(arm) - ancestors:
            raise ValueError("Arm joints must be movable ancestors of the requested links")
        if len(set(group + gripper)) != len(group + gripper):
            raise ValueError("Arm and gripper joints must be unique and disjoint")
        if any(name not in position_joints or by_name[name].type not in SCALAR_JOINT_TYPES for name in controlled):
            raise ValueError("EEF control requires scalar joints with position actuators")
        limits = position_limits(ir, controlled)
        self._ir = ir
        solver_ir = self.world._eef_solver_ir(ir)
        if isinstance(self.solver, PortableIK):
            self.solver.setup(solver_ir, self.links, arm, num_envs=self.world.batch_size)
        else:
            self.solver.setup(solver_ir, self.links, arm)
        q_space = self.world.state_space[self.entity][f.JOINT_POS]
        self._dtype = dtype = q_space.dtype
        self._body_ids = self._index([self.world.index[self.entity].body_names.index(body) for body in bodies])
        body_names = [link.name for link in ir.links]
        self._fk_ids = self._index([body_names.index(body) for body in bodies])
        self._offsets = self._array(offsets, dtype)
        slices = joint_slices(ir)
        qi = [slices[j][0] for j in controlled]
        self._q_ids = self._index(qi)
        self._replace_ids = self._substitute_ids(q_space.shape[-1], qi)
        self._grip_replace_ids = self._substitute_ids(q_space.shape[-1], qi[len(arm):])
        self._lo, self._hi = [self._array([getattr(limits[j], k) for j in controlled], dtype) for k in ("lower", "upper")]
        self._actuator_ids = tuple(i for i, a in enumerate(ir.actuators) if a.command_kind == "position" and a.joint in controlled)
        self._target_ids = self._index([controlled.index(ir.actuators[i].joint) for i in self._actuator_ids])
        command_joints = tuple(ir.actuators[i].joint for i in self._actuator_ids)
        self._max_change, speed_metadata = bind_max_joint_speed(
            self.max_joint_speed, command_joints, self.control_timestep, backend=self.backend,
            dtype=self.world.state_space[self.entity][f.ACTUATOR_TARGET_POS].dtype, device=self.device)
        self._retry_max_change = None
        if self._max_change is None and hasattr(self.solver, "home_retry_rows"):
            speeds = {}
            for name in arm:
                speed = limits[name].velocity
                speeds[name] = speed if speed is not None and isfinite(speed) else (
                    .1 if by_name[name].type == "prismatic" else 1.)
            self._retry_max_change, _ = bind_max_joint_speed(
                speeds, command_joints, self.control_timestep, backend=self.backend,
                dtype=self.world.state_space[self.entity][f.ACTUATOR_TARGET_POS].dtype, device=self.device)
        if self._max_change is not None or self._retry_max_change is not None:
            self._command_ids = self._index(self._actuator_ids)
            # A joint may have more than one position drive. Each drive's
            # limit uses its own L1 history; FK and warm starts use the first.
            self._primary_commands = self._index([command_joints.index(joint) for joint in controlled])
        rotation_names = ("qw", "qx", "qy", "qz") if self.rotation == "quat_wxyz" else ("rx", "ry", "rz")
        self._pose_width = 3 + len(rotation_names)
        self._pose_size = len(self.links) * self._pose_width
        target_names = [link.name if isinstance(link, Frame) else link for link in self.links]
        names = [f"{link}.{key}" for link in target_names for key in ("x", "y", "z", *rotation_names)]
        pose_units = ["m"] * 3 + ["1" if self.rotation == "quat_wxyz" else "rad"] * len(rotation_names)
        gripper_units = [joint_units(by_name[j].type)[0][0] for j in gripper]
        home_meta = {}
        if self.home_joint_speed is not None:
            keyframe = ir.keyframes.get("home", {})
            home = {joint: min(limits[joint].upper, max(limits[joint].lower,
                                                       keyframe.get(joint, by_name[joint].default_position)))
                    for joint in arm}
            self._home = self._array(list(home.values()), dtype)
            home_meta = {"home_joints": home, "home_joint_speed": self.home_joint_speed}
        self.action_space = self._box((self._pose_size + len(gripper) + bool(home_meta),), dtype, meta=action_metadata(
            control="eef_pose", mode=self.mode, frame=self.frame, rotation=self.rotation,
            names=names + list(gripper) + (["joint_home"] if home_meta else []),
            units=pose_units * len(self.links) + gripper_units + (["1"] if home_meta else []),
            solver=getattr(self.solver, "name", type(self.solver).__name__), links=target_names,
            joint_names=list(arm), gripper_joints=list(gripper), gripper_mode="absolute" if gripper else None,
            max_joint_speed=speed_metadata, **home_meta))
        saved = self.world._controller_state
        if not saved.registered(self.entity, self.name):
            space = self._box((len(arm),), dtype, meta=metadata(
                "controller", names=list(arm), units=[joint_units(by_name[j].type)[0][0] for j in arm]))
            saved.register(self.entity, self.name, space, self._current_arm())
        self.after_reset(priority=priority, mask=mask)

    def _substitute_ids(self, width, coords):
        ids = list(range(width))
        for i, j in enumerate(coords):
            ids[j] = width + i
        return self._index(ids)

    def _current_arm(self):
        return self.world.state()[self.entity][f.JOINT_POS][:, self._q_ids[:len(self._arm)]]

    def after_reset(self, *, priority=0, mask=None):
        self._action = None
        xp = self.backend
        shape = (self.world.batch_size, len(self.links))
        if self._info is None or mask is None:
            zeros = xp.zeros(shape, dtype=self._dtype, device=self.device)
            self._info = self._errors(zeros, zeros)
        else:
            rows = self._array(mask, xp.default_boolean_dtype)[:, None]
            self._info = self._errors(xp.where(rows, 0, self._info["position_error"]),
                                      xp.where(rows, 0, self._info["rotation_error"]))
        q = self._current_arm()
        if mask is not None:
            q = q[self._index(self.world._row_ids(mask))]
        saved = self.world._controller_state
        saved.write(self.entity, self.name, q, mask=mask, packed=True)

    def set_next_action(self, action):
        self._action = None
        if action is None:
            return
        action = self._array(action, self.action_space.dtype)
        if action.shape != self.action_space.shape:
            raise ValueError(f"Expected {self.name!r} action shape {self.action_space.shape}, got {action.shape}")
        self._action = action

    def _quaternion(self, r):
        xp = self.backend
        if self.rotation == "axis_angle":
            angle = xp.sqrt(xp.sum(r * r, axis=-1, keepdims=True))
            half = angle * 0.5
            safe = xp.where(angle > 1e-6, angle, 1.)
            return xp.concat((xp.cos(half), r * xp.where(angle > 1e-6, xp.sin(half) / safe, 0.5)), axis=-1)
        scale = xp.max(xp.abs(r), axis=-1, keepdims=True)
        r = r / scale
        return r / xp.sqrt(xp.sum(r * r, axis=-1, keepdims=True))

    def _target(self, action, state):
        xp = self.backend
        raw = action[:, :self._pose_size].reshape(self.world.batch_size, len(self.links), self._pose_width)
        rot = self._quaternion(raw[..., 3:])
        root = state[self.entity][f.ROOT_POSE][:, None]
        pos = raw[..., :3]
        if self.mode == "delta":
            current = compose_pose(self.world.body_poses(self.entity, state)[:, self._body_ids], self._offsets, xp)
            if self.frame == "base":
                current = relative_pose(root, current, xp)
            # Rotate orientation but not the link position itself.
            rot = compose_pose(xp.concat((xp.zeros_like(pos), rot), axis=-1), current, xp)[..., 3:]
            pos = current[..., :3] + pos
        target = xp.concat((pos, rot), axis=-1)
        return relative_pose(root, target, xp) if self.frame == "world" else target

    def _errors(self, pos, rot):
        return {"position_error": pos, "rotation_error": rot,
                "unreachable": self.backend.any((pos > 1e-3) | (rot > 1e-2), axis=-1)}

    def get_info(self):
        return self._info

    def pre_environment_step(self, dt, *, priority=0):
        xp = self.backend
        action, self._action = self._action, None
        state = self.world.state()
        entity = state[self.entity]
        q = entity[f.JOINT_POS]
        current = q[:, self._q_ids]
        width = len(self._arm)
        if action is None:
            values = xp.clip(current, self._lo, self._hi)
            zeros = xp.zeros((self.world.batch_size, len(self.links)), dtype=self._dtype, device=self.device)
            self._info = self._errors(zeros, zeros)
        else:
            target = self._target(action, state)
            q_init = current[:, :width]
            grip = xp.clip(action[:, self._pose_size:self._pose_size + len(self.gripper_joints)],
                           self._lo[width:], self._hi[width:])
            saved = self.world._controller_state
            if getattr(self.solver, "uses_joint_context", False):
                fixed = xp.concat((q, grip), axis=-1)[:, self._grip_replace_ids] if self.gripper_joints else q
                solved = self.solver.solve(xp.to_numpy(target), xp.to_numpy(q_init), joint_pos=xp.to_numpy(fixed),
                                           warm_start=xp.to_numpy(saved.read(self.entity, self.name)))
            else:
                solver = self.solver
                if getattr(solver, "uses_gripper_command", False):
                    solved = solver.solve(target, q_init, gripper_command=grip if self.gripper_joints else None)
                else:
                    solved = solver.solve(target, q_init)
            solved = self._array(solved, self._dtype)
            if solved.shape != q_init.shape:
                raise ValueError(f"IK solver must return joint positions with shape {q_init.shape}")
            if self.home_joint_speed is not None:
                home_active = action[:, -1:] >= .5
                previous = saved.read(self.entity, self.name)
                rate = self.home_joint_speed * dt
                home_target = previous + xp.clip(self._home - previous, -rate, rate)
                solved = xp.where(home_active, home_target, solved)
            values = xp.clip(xp.concat((solved, grip), axis=-1), self._lo, self._hi)
        commands = values[:, self._target_ids]
        from_home = None if action is None else getattr(self.solver, "home_retry_rows", None)
        if self._max_change is not None:
            previous = entity[f.ACTUATOR_TARGET_POS][:, self._command_ids]
            commands = limit_target(xp, commands, previous, self._max_change)
            values = commands[:, self._primary_commands]
        elif from_home is not None and self._retry_max_change is not None:
            rows = self._array(from_home, xp.default_boolean_dtype)[:, None]
            if self.home_joint_speed is not None:
                rows = rows & ~home_active
            previous = entity[f.ACTUATOR_TARGET_POS][:, self._command_ids]
            commands = xp.where(rows, limit_target(xp, commands, previous, self._retry_max_change), commands)
            values = commands[:, self._primary_commands]
        if action is not None:
            commanded = xp.concat((q, values), axis=-1)[:, self._replace_ids]
            root = self._array((0., 0., 0., 1., 0., 0., 0.), self._dtype)
            pose = body_poses_from_joints(self._ir, xp.broadcast_to(root, (len(q), 7)), commanded,
                                          backend=xp, device=self.device)[:, self._fk_ids]
            pos, rot = pose_errors(target, compose_pose(pose, self._offsets, xp), xp)
            if self.home_joint_speed is not None:
                pos, rot = xp.where(home_active, 0., pos), xp.where(home_active, 0., rot)
            self._info = self._errors(pos, rot)
        issue_targets(self.world, self.entity, "position", commands, self._actuator_ids)
        self.world._controller_state.write(self.entity, self.name, values[:, :width])
