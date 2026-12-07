# Controllers

Every physics backend implements **joint targets** (position, velocity, effort) through actuators with the IR's physical gains: that is `world.set_actuator_targets(entity, kind, values, actuator_ids, mask)`, and the `ActuatorTargetNode` action. Above that, a **controller node** turns a higher-level action into joint targets every control step.

## The standard end-effector controller

`EEFPoseController` (in `unienv_sim.controllers`) is the one standard definition of an end-effector action. Every implementation, portable or native, must meet it, and the conformance kit checks it by tracking reference trajectories.

```text
EEFPoseController(world, name, entity, links, joints=None, *, mode="delta", frame="base",
                  rotation="axis_angle", solver=None, gripper_joints=None)
```

| Option | Values | Meaning |
| --- | --- | --- |
| `links` | link or IR frame names | The controlled links (TCPs); several links are solved together |
| `mode` | `"absolute"`, `"delta"` | A delta is relative to the **current measured** link pose, not the previous target |
| `frame` | `"base"`, `"world"` | The frame targets are expressed in |
| `rotation` | `"axis_angle"` (rotation vector, rad), `"quat_wxyz"` | Orientation deltas compose on the left, in `frame` |
| `joints` | joint names | The arm joints to solve for; by default the position-actuated ancestors of the links |
| `gripper_joints` | joint names | Appended to the action as **absolute** joint positions, even in delta mode |
| `solver` | `None`, `"native"`, `"portable"`, a `Solver` | See below |

The action is flat and batched: `(N, L * (3 + R) + G)` for `L` links, `R = 3` (axis-angle) or `4` (quaternion), and `G` gripper joints. Each link's position and rotation are contiguous, in the requested link order. Targets outside the reachable or joint-limit range are projected onto feasible joint configurations; the controller commands the actuators of the controlled joints in canonical actuator order, intersecting position control ranges with joint limits.

The node's `info` reports, per environment and link, `position_error` (m) and `rotation_error` (rad) of the commanded joint solution, and `unreachable` when the residual is above 1 mm or 0.01 rad. That flag is a result of the local solve, not proof that no other IK branch could reach the pose.

The action space metadata records `control="eef_pose"`, the mode, frame and rotation, and the solver actually used, so a policy or dataset can tell an absolute base-frame pose from a delta.

## Solvers

| `solver` | Behavior |
| --- | --- |
| `None` (default) | The backend's native controller if one is registered, otherwise the portable solver |
| `"native"` | The registered native override; an error if there is none |
| `"portable"` | `PortableIK`: PyRoki if the `ik` extra is installed, NumPy damped least squares otherwise |
| a `Solver` instance | Used as given, e.g. `NumpyDampedLeastSquaresIK()` or `PyRokiIK()` |

The portable solvers build their robot model from the same asset IR the simulator uses, so their kinematics can't disagree with it. Use `solver="portable"` when the same action must produce the same joint targets on every simulator (comparisons, drift checks). Portable IK optimizes scalar joints only, uses current coordinates for passive ancestors (including floating bases), and does not avoid collisions.

On `main`, Genesis registers a native override (batched Genesis IK, the default there); MuJoCo and MuJoCo Warp use the portable solver. More solvers can be registered under the `unienv_sim.solvers` entry-point group; the core registers `portable`, `pyroki` and `numpy-dls`.

## Warm start as L1 state

The generic controller keeps the last joint solution as a warm start, exposed as optional L1 state at `state[entity]["controller"][node_name]` on backends that implement the helper hooks (the reference and MuJoCo backends do). Recording and restoring L1 state therefore resumes control exactly. See [Writing a Backend Plugin](../guides/writing-a-backend.md#controller-state) for the hooks.

## Learn more

- [End-Effector Control](../guides/eef-control.md): a runnable FR3 example on MuJoCo.
- [Control Validation](../design/control-validation.md): tracking measurements on the reference backend and MuJoCo, with reproduction commands.
