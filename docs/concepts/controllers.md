# Controllers

Every physics backend implements **joint targets** (position, velocity, effort) through actuators with the IR's physical gains: that is `world.set_actuator_targets(entity, kind, values, actuator_ids, mask)`, and the `ActuatorTargetNode` action. Above that, a **controller node** turns a higher-level action into joint targets every control step.

## Gravity feedforward for joint targets

```python
arm = ActuatorTargetNode(world, "arm", "robot", joints=["shoulder", "elbow"],
                         kind="position", gravity_compensation=1.0)
```

`gravity_compensation` is a finite nonnegative scale. The default `0.` leaves the servo unchanged. At `1.` the controller counters the gravity load of the selected joints' articulated subtrees, including attached tools but not grasped objects. A smaller or larger scale models under- or over-compensation. Each control interval samples the current configuration and masses per environment and adds that effort to the servo **before** force limits. The target and its limits are unchanged. Gravity remains active elsewhere; this is not `RobotSpec.disable_gravity`.

Local MuJoCo CPU uses inverse dynamics at zero velocity and acceleration, then writes the actuator's affine bias. Body `gravcomp` routed through `actuatorgravcomp` would affect unselected ancestors and bypass individual actuator force limits. Genesis projects link weights onto the joint axes and updates the constant term of the native PD bias. For velocity commands it uses PD mode with zero position gain because Genesis 1.5 velocity-only mode ignores that term.

Use one direct scalar position or velocity servo per selected joint. Unsupported adapters and transmissions (including named `actuators=`, effort commands, PID or tendon drives and non-native Genesis servos), slots and entities with body gravity cancellation raise `UnsupportedError` when compensation is requested.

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
| `None` (default) | Bounded portable IK on the bundled backends |
| `"native"` | The registered native override; an error if there is none |
| `"portable"` | `PortableIK`: mink for one environment, PyRoki for multiple environments (requires the `ik` extra) |
| a `Solver` instance | Used as given, e.g. `MinkIK()` or `PyRokiIK()` |

The portable solvers build their robot model from the same asset IR the simulator uses, so their kinematics can't disagree with it. Use `solver="portable"` when the same action must produce the same joint targets on different simulators with the same world batch size (comparisons, drift checks). Portable IK optimizes scalar joints only, uses current coordinates for passive ancestors (including floating bases), and does not avoid collisions.

Genesis and the Isaac family offer native IK as an opt-in with `solver="native"`. Hosted Genesis requires `solver="portable"`. To use a custom solver, pass a `Solver` instance directly. See [End-Effector Control](../guides/eef-control.md#solvers) for the current-first solve and rate-limited home retry.

## Warm start as L1 state

The generic controller keeps the last commanded joint solution as a fallback, exposed as optional L1 state at `state[entity]["controller"][node_name]` on backends that implement the helper hooks (the reference and MuJoCo backends do). Recording and restoring L1 state therefore resumes control exactly. See [Writing a Backend Plugin](../guides/writing-a-backend.md#controller-state) for the hooks.

## Learn more

- [End-Effector Control](../guides/eef-control.md): a runnable FR3 example on MuJoCo.
- [Control Validation](../design/control-validation.md): tracking measurements on the reference backend and MuJoCo, with reproduction commands.

## Defaults from a robot package

A part can supply a named table in `package.toml`. For example, an arm may
export an interface frame named `flange` and declare:

```toml
[controllers.arm]
links = "flange"
joints = ["joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "joint7"]
max_joint_speed = 0.4
```

Use `EEFPoseController.from_asset(world, "arm", "robot", frame="world")` to
create a controller from the table. Explicit arguments win, including `None`
for optional settings such as `max_joint_speed`. Pass `controller="arm"` to
select that table if the node has a different name. The plain constructor
continues to use its own defaults.

An assembly inherits these tables, prefixing controller names and their
link/frame and joint names with the mount prefix. In `[composition.controllers.arm]`,
`links = "tcp"` retargets the inherited arm controller to the assembly's TCP
without changing its joints or speed. Override tables use **assembled names**;
each supplied field replaces the inherited field. Gripper defaults use `joints`,
`open_targets` and `close_targets` (maps of joint name to position in SI units).

Named keyframes are independent of controller defaults. A recipe can override
**any** inherited keyframe, not just `home`, using `[composition.keyframes.NAME]`.
Set only the joints you want to change; unspecified coordinates keep their
inherited values. A keyframe describes an initial pose, not a motion plan.
