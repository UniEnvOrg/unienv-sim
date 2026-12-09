# End-Effector Control

`EEFPoseController` turns end-effector poses into joint targets every control step. The [Controllers](../concepts/controllers.md) page defines the action; this guide drives a Franka FR3 on MuJoCo.

## Example

```python
--8<-- "examples/eef_control.py"
```

Output:

```text
(2, 7)
{'control': 'eef_pose', 'mode': 'absolute', 'frame': 'base', 'rotation': 'quat_wxyz', 'solver': 'numpy_dls'}
tracking error (mm): [3.7 3. ]
IK residual (m): 3e-07 unreachable: [False False]
```

The IK residual is the error of the commanded joint solution, essentially zero. The remaining few millimetres of tracking error are physics: the Menagerie FR3's position servos hold the arm against gravity with finite gains, so the arm sags slightly below the commanded pose. Use `LinkPoseNode` to observe the achieved pose, as here, and the controller's `info` to see what it commanded.

## Choosing the action

| You want | Use |
| --- | --- |
| Small steps from wherever the arm is (teleoperation, most policies) | `mode="delta"`. A delta is relative to the **measured** pose, so it doesn't accumulate a lag; under PD lag the arm moves less than the sum of the commanded deltas. |
| A target that stays put (scripted motions, goal-conditioned policies) | `mode="absolute"` |
| Targets that move with the robot's base | `frame="base"` (the default) |
| A rotation a network can output | `rotation="axis_angle"` (3 numbers, the default); `"quat_wxyz"` for quaternions (normalized for you, but must be nonzero) |
| A gripper | `gripper_joints=[...]`: absolute joint positions appended to the action, even in delta mode |
| Several end effectors (bimanual, fingertips) | `links=[...]`: solved together, one xyz + rotation block per link in the requested order |

The action layout is `(N, L * (3 + R) + G)`: for each of the `L` links, position then rotation (`R` = 3 or 4), then the `G` gripper joints.

## Solvers

The bundled backends default to bounded portable IK: PyRoki when the `ik` extra is installed, NumPy damped least squares otherwise. The example passes `NumpyDampedLeastSquaresIK()` explicitly to skip JAX compilation in a short script. Use `solver="native"` to opt into Genesis or Isaac's local IK. It can stall near joint limits even when another joint configuration reaches the target. The action space's `metadata["solver"]` identifies the implementation actually used.

**Native IK follow-up:** make the native iterations account for active joint bounds and retain the lowest-residual feasible result instead of clipping an unconstrained update. The side-on drawer pregrasp is a regression case. `unreachable` is a residual diagnostic, not proof that the pose is infeasible.

Both portable solvers bound the solution by the joint limits intersected with the actuators' control ranges, start from the controller's warm start and the current joints, and report `unreachable` when the residual stays above 1 mm or 0.01 rad. That flag is local: another IK branch might reach the pose. Portable IK does not avoid collisions.

## Joints the controller drives

By default the controller drives the position-actuated movable ancestors of the requested links, minus the gripper joints, and commands their actuators in canonical actuator order. Pass `joints=[...]` to choose a subset. Every controlled joint must be scalar and have a position actuator.

## A gripper without an arm

Use the asset-library mount part `robots/parts/mounts/floating_6dof` as the root of a `Composition`, and attach the EEF’s `mount` to its `child` frame. Place the composed robot with `RobotSpec(..., base_pose=..., fixed_base=True)`. The stage has no visual or collision geometry. Its six moving links have small positive mass and inertia, so the joint drives, downstream payload, and contact forces are simulated normally.

Command the position actuators `x`, `y`, `z` (metres in the base frame) and `roll`, `pitch`, `yaw` (radians about successive **local** X, Y, and Z axes), or use `EEFPoseController` on the mounted EEF’s TCP. The authored travel is ±0.5 m on each linear axis, ±π on roll and yaw, and ±1.45 rad on pitch, inside the Euler singularities. For a different payload or timestep, retune the native defaults with `AssetOverrides` just as you would for an arm.

## Measurements

[Control Validation](../design/control-validation.md) reports tracking of circles, lines and orientation sweeps on the reference backend and on MuJoCo with PD, gravity and contacts, for the FR3 and other arms and hands, with the commands to reproduce them. The conformance kit runs the same contract and a short tracking probe on every physics backend.
