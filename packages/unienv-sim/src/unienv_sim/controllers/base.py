"""The standard end-effector controller.

Action: an end-effector target per controlled link: absolute or delta, position + orientation, in the
"base" or "world" frame (action metadata: control="eef_pose", mode, frame, rotation). The controller
turns it into joint targets each control step.

Definition every implementation must meet (checked by the controller conformance tests by tracking
reference trajectories): ``delta`` is relative to the *current* link pose (not the previous target);
orientation deltas are axis-angle composed on the left in ``frame``; targets outside the reachable or
joint-limit range are clamped to the nearest feasible joint configuration; the output is position
targets for the arm joints in canonical order.

``solver``: ``"native"`` (the backend's built-in controller, registered as an override of this node;
the default where one exists), ``"portable"`` (a backend-independent solver, the default where there is
none, and the choice for identical joint targets across simulators), or a ``Solver`` instance. The
solver actually used is recorded in the action metadata.
"""

from __future__ import annotations

from typing import Any, Literal, Optional, Protocol, Sequence, Union, runtime_checkable

from unienv_interface.world import WorldNode

from ..world.sim_world import SimWorld


@runtime_checkable
class Solver(Protocol):
    """A batched IK solver built from the asset IR (so its kinematics match the simulator's)."""

    def setup(self, ir: Any, links: Sequence[str], joints: Sequence[str]) -> None: ...

    def solve(self, target_poses: Any, q_init: Any, mask: Any = None) -> Any:
        """target_poses (n, L, 7) in the robot base frame, q_init (n, J) -> q (n, J)."""
        ...


class EEFPoseController(WorldNode):
    def __init__(self, world: SimWorld, name: str, entity: str, links: Union[str, Sequence[str]],
                 joints: Optional[Sequence[str]] = None, *,
                 mode: Literal["absolute", "delta"] = "delta", frame: Literal["base", "world"] = "base",
                 rotation: Literal["quat_wxyz", "axis_angle"] = "axis_angle",
                 solver: Union[Literal["native", "portable"], Solver, None] = None,
                 gripper_joints: Optional[Sequence[str]] = None):
        """``solver=None``: native where the backend has a built-in controller, otherwise portable."""
        raise NotImplementedError
