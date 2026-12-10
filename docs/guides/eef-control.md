# End-Effector Control

`EEFPoseController` turns end-effector poses into joint targets every control step. The [Controllers](../concepts/controllers.md) page defines the action; this guide drives a Franka FR3 on MuJoCo.

## Example

```python
--8<-- "examples/eef_control.py"
```

Output:

```text
(2, 7)
{'control': 'eef_pose', 'mode': 'absolute', 'frame': 'base', 'rotation': 'quat_wxyz', 'solver': 'pyroki'}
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

The bundled backends default to `solver="portable"`. A one-environment world uses [mink](https://github.com/kevinzakka/mink), which solves a differential IK QP on a kinematics-only MJCF exported from the robot IR. A world with more than one environment uses [PyRoki](https://github.com/chungmin99/pyroki) with batched, JIT-compiled solves. A mask selecting one row in a larger world still uses PyRoki. Install `unienv-sim[ik]` for a core-only setup; backend packages already pull in the extra. Missing dependencies raise `IKUnavailableError`, not a solver fallback. The action space's `metadata["solver"]` names the implementation actually used.

PyRoki uses the GPU when JAX selects an available GPU device. If it runs on CPU, it still solves batches with PyRoki and emits `IKCPUWarning` once per process. For NVIDIA acceleration, install `jax[cuda12]` (or the extra matching your CUDA version) and make the device visible to JAX. Before loading solver dependencies, portable IK defaults `XLA_PYTHON_CLIENT_PREALLOCATE` to `false` without overriding an explicit value. An existing GPU client cannot be reconfigured; set the variable before the first JAX GPU operation if your application uses JAX directly.

Both solvers bound the solution by joint limits intersected with the position actuators' control ranges. They try the current joints first, evaluate the clamped result with forward kinematics, then retry just the failed rows from the authored `home` keyframe (or the default joint coordinates). If neither seed converges, the lower-residual result wins, with ties favoring the current-seeded result. The checkpointed previous command remains a fallback if it improves on both failed attempts. A home-seeded solution can be on a different arm configuration: when no `max_joint_speed` is set, commands from that retry are limited from the previous actuator target using the authored arm joint velocity limits (fallback: 1 rad/s for angular joints or 0.1 m/s for slides). Other pose commands and gripper commands are unchanged by this retry cap.

Use `solver="native"` to opt into local Genesis or Isaac IK. Native Genesis uses the same current-first home retry; its current-seeded attempt can still stall against joint limits. Hosted Genesis rejects native IK with `IKUnavailableError`; use `solver="portable"` on the client. `unreachable` means the commanded result misses 1 mm or 0.01 rad, not that the pose is globally infeasible. This diagnostic can be true during a rate-limited move. Portable IK does not avoid collisions.

## Joints the controller drives

By default the controller drives the position-actuated movable ancestors of the requested links, minus the gripper joints, and commands their actuators in canonical actuator order. Pass `joints=[...]` to choose a subset. Every controlled joint must be scalar and have a position actuator.

## A gripper without an arm

Use the asset-library mount part `robots/parts/mounts/floating_6dof` as the root of a `Composition`, and attach the EEF’s `mount` to its `child` frame. Place the composed robot with `RobotSpec(..., base_pose=..., fixed_base=True)`. The stage has no visual or collision geometry. Its six moving links have small positive mass and inertia, so the joint drives, downstream payload, and contact forces are simulated normally.

Command the position actuators `x`, `y`, `z` (metres in the base frame) and `roll`, `pitch`, `yaw` (radians about successive **local** X, Y, and Z axes), or use `EEFPoseController` on the mounted EEF’s TCP. The authored travel is ±0.5 m on each linear axis, ±π on roll and yaw, and ±1.45 rad on pitch, inside the Euler singularities. For a different payload or timestep, retune the native defaults with `AssetOverrides` just as you would for an arm.

## Measurements

[Control Validation](../design/control-validation.md) reports tracking of circles, lines and orientation sweeps on the reference backend and on MuJoCo with PD, gravity and contacts, for the FR3 and other arms and hands, with the commands to reproduce them. The conformance kit runs the same contract and a short tracking probe on every physics backend.
