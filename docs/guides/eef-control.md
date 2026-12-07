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
IK residual (m): 2.8115454e-07 unreachable: [False False]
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

MuJoCo has no built-in IK, so the default there is the portable solver (on Genesis, the default is its native batched IK override): PyRoki when the `ik` extra is installed, NumPy damped least squares otherwise. The example passes `NumpyDampedLeastSquaresIK()` explicitly to skip JAX compilation in a short script. Pass `solver="portable"` when actions must give identical joint targets on every backend, for comparisons and drift checks. The solver used is in `env.action_space.metadata["solver"]`.

Both portable solvers bound the solution by the joint limits intersected with the actuators' control ranges, start from the controller's warm start and the current joints, and report `unreachable` when the residual stays above 1 mm or 0.01 rad. That flag is local: another IK branch might reach the pose. Portable IK does not avoid collisions.

## Joints the controller drives

By default the controller drives the position-actuated movable ancestors of the requested links, minus the gripper joints, and commands their actuators in canonical actuator order. Pass `joints=[...]` to choose a subset. Every controlled joint must be scalar and have a position actuator.

## Measurements

[Control Validation](../design/control-validation.md) reports tracking of circles, lines and orientation sweeps on the reference backend and on MuJoCo with PD, gravity and contacts, for the FR3 and other arms and hands, with the commands to reproduce them. The conformance kit runs the same contract and a short tracking probe on every physics backend.
