# Controllers

Every physics backend implements **joint targets** (position, velocity, effort) through actuators with the IR's physical gains: that is `world.set_actuator_targets(entity, kind, values, actuator_ids, mask)`, and the `ActuatorTargetNode` action. Above that, a **controller node** turns a higher-level action into joint targets every control step.

## Joint target interpolation

Set `RobotSpec.target_interpolation` to `"linear"` to smooth stepped position
commands. For example, on a robot assembled with a hand:

```python
from dataclasses import replace

robot = replace(embodiment.robot_spec(), target_interpolation="linear")
```

This covers **all joint-position drives** on that robot, including named drives
and the gripper or fingers. It does not change velocity or effort commands. By
default (`None`) each command takes effect in one step, as in older recordings.
The scene in episode metadata records the option; `episode.scene()` restores it.

Stock nodes, including IK controllers, interpolate the **physical target** after
mapping the action, clipping it to its range and applying any `max_joint_speed`
limit. At release the start `p` is the last effective target, not the measured
joint position. For a command `T` and `n` world ticks per update, the target
before tick `k` (counting from 0 at release) is `p + (T - p) * (k + 1) / n`.
The last tick writes `T` exactly. The new target then holds until replaced.
A world tick is the adapter's `timestep × substeps`: the target is constant over
those native substeps. With multiple updates per control interval, each update
uses its own period, not the entire interval.

With `CommandLatency`, the recorded switch tick releases the command and starts
the ramp. For example, at 15 Hz with 68 world ticks per control step, a delay of
12 ticks starts the ramp at tick 12. It reaches `T` on tick 11 of the next
interval. An earlier release interrupts a ramp and starts from the value already
reached. Latency still requires one update per control step. Reset and reload
apply targets immediately and cancel ramps for the affected environments only.
Direct `world.set_actuator_targets(...)` calls outside `env.step` are immediate;
to schedule a ramp from a custom loop, use `world.stage_targets` as below.

Checkpoints store effective position targets, not in-flight ramps. Restoring
those targets holds them on the restored rows until another command releases.

MuJoCo CPU, MJWarp and Isaac Lab Newton support interpolation
(`tick_interpolated_targets`). Newton publishes effective targets before the
physics graph runs, for both explicit drives and native servos. A backend
without interpolation, or a named position drive on a tendon rather than a joint,
rejects this request by default. To keep unsupported drives stepped, pass
`fallback_policy={"*": {"actuator.target_interpolation": ["step_hold"]}}` to
`make_world`. The build report records the approximation, naming each affected
tendon drive. Supported joint drives still interpolate.

### Grasped objects in fast swings (MuJoCo family)

Interpolation removes the jerks that stepped targets put into a grasp. A
separate, smaller effect remains on MuJoCo CPU, MJWarp and MJX: an object held
firmly in a gripper that swings quickly slides slowly **outward**, away from the
pivot. This is not a weak grip. MuJoCo's friction rows damp the relative
sliding velocity but do not supply the centripetal acceleration of a rotating
contact frame, and nothing pulls back drift that has already happened. The
drift grows with the square of the swing speed and with the friction rows'
time constant, and gets *worse* at smaller timesteps:

    drift ≈ (1/B − h/2) ∫ r ω² dt,   B = 2 / (max(timeconst, 2h) × solimp[1])

with `h` the timestep, `r` the object's distance from the pivot and `ω` the
swing rate. In a test with a 40 mm cube held 0.5 m from a yaw joint swinging at
up to 3.75 rad/s, at 2 ms with stiff pads, the cube moved about 11 mm per two
swings while every contact used less than 4% of its friction limit. More
friction, `noslip` iterations, more contact points or more solver iterations do
not remove it. Softer contacts reduce it (about 4 mm); pad-specific
direct-reference damping on the finger pads (for example
`solref="-40000 -752" solimp=".8 .8 .001 .5 2"`) or an explicit MJCF `<pair>`
with `solreffriction="-1 -720"` can bring it under 1 mm. Those settings are timestep-specific
numerical compensation, not measured material properties, so they are not
defaults; validate approach, impacts and other payloads before using them.

## Command latency

`CommandLatency` delays **physical actuator targets**. It adds no policy inputs or outputs.
By default there is no delay. Add the node alongside the entity's ordinary controls:

```python
from unienv_sim import make_env
from unienv_sim.nodes import CommandLatency

# handle = embodiment.attach(world) for a bimanual robot
arm_bus = {"delay_s": .011, "jitter": {"kind": "uniform", "width_s": .002}}
delay = CommandLatency(world, handle.entity, {
    "arms.left": arm_bus,
    "arms.right": arm_bus,
    "hands": 0.,
}, embodiment=handle.embodiment)
env = make_env(world, [*handle.nodes(action="joint"), delay])
```

`arms` and `hands` select the active joints in the embodiment's arm and hand/gripper
profiles. Append a side (for example `hands.right`) to narrow a role. You may also
use canonical actuator names or zero-based actuator indices. Without an embodiment,
`{"motor_a": .011, 3: .004}` delays two individual actuators, while
`{"bus": {"actuators": ["motor_a", "motor_b"], "delay_s": .011}}` names an explicit
group. An actuator selection overrides a side, which overrides a role. Conflicting
selectors at the same level are errors. Unspecified actuators have zero delay.

Several nodes can control disjoint parts of the same robot. For example, instead
of the single `delay` node above, use:

```python
arms = CommandLatency(world, handle.entity, {"arms.left": arm_bus, "arms.right": arm_bus},
                      embodiment=handle.embodiment, name="arm_latency")
hands = CommandLatency(world, handle.entity, {"hands": .004},
                       embodiment=handle.embodiment, name="hand_latency")
env = make_env(world, [*handle.nodes(action="joint"), arms, hands])
```

Names must be unique across the world (default: `{entity}_latency`). Each node
claims exactly the actuators its selectors match, **including explicit zero delays**.
Overlapping nodes are errors; selector precedence applies only within one node.
Unclaimed commands are immediate. The nodes share one scheduling mode and stage
one batched write per command kind each interval, with separate delay queues.
Give explicit groups distinct labels when possible: reusing a shared jitter label
on two disjoint lists adds the node name to each random stream's key. Reordering
nodes preserves draws; creating or removing a label collision changes those streams.

Use seconds for jitter. On reset, each environment draws a continuous uniform
offset between `-width_s` and `+width_s` and keeps it for the episode. In this
example each arm has its own draw, shared by that arm's actuators. Its requested
delay ranges from 9 to 13 ms. A declaration for `arms` would share one draw across
both arms. Use `"scope": "independent"` for a separate draw per actuator. An
overridden delay inherits the group's jitter; `"jitter": {"kind": "fixed"}` removes it.

On MuJoCo CPU, MJWarp, MJX and `isaaclab-newton`, local or hosted, a physics tick means one
`world.step()` of duration `world.world_timestep`, not an internal solver substep.
Add the offset **before** rounding the delay up to whole ticks:
`max(0, ceil((delay_s + offset) / world.world_timestep))`. Without jitter,
11 ms means **12 ticks** at 0.98 ms (11.76 ms) or **6 ticks** at 2.02 ms (12.12 ms).
During the first `k` ticks the previous target remains in force. A delay spanning
control intervals uses a FIFO of commands plus the remaining ticks. A masked reset
refills only the selected rows with the reset targets.
`world.build_report()["command_latency"][delay.name]` reports the entity, actuator order,
nominal ticks, requested and realised seconds, and signed errors.
`min_realised_delay_s` and `max_realised_delay_s` are observed extrema across the
current environments and the actuators claimed by that node (including explicit
zero delays), not theoretical bounds. `actuator_min_realised_delay_s` and
`actuator_max_realised_delay_s` give one such range per actuator in the same order.
`delay.switch_tick` contains only these columns. Use `list(delay.indices.values())`
to find their column numbers in the full entity target array.

`max_abs_delay_error_s` is the largest absolute difference between realised and
requested delay across environments and actuators, including tick rounding. For
example, 11 ms at 2.02 ms per tick gives an error of 1.12 ms without jitter.
`max_step_quantization_error_s` is a **bound** on the control-boundary
approximation only: zero for native scheduling, half a control interval for the
`step_quantized` fallback.

For tick-based experiments the advanced form `"jitter": {"ticks": "uniform", "width": 2}`
instead draws an integer from −2 through +2, added to the nominal tick count.
Use `{"ticks": "fixed"}` for no jitter. Do not mix tick and second keys.

On `isaaclab-newton` the host applies masked target writes before the corresponding
physics solve. For example, at 15 Hz control, setting `options={"timestep": 1 / (15 * 67)}`
on `make_world` gives 67 ticks of about 0.995 ms each. An 11 ms request without jitter
switches at tick 12, within that control step.

On MJWarp and MJX the `SimWorld` interface stages each selection once per control
interval. Validation and the FIFO still run on the host. The device compares each
actuator's switch tick with its clock inside the CUDA graph or JIT step. Changing
only delays, targets or interval length does not recapture or retrace the step.
A switch at the interval boundary updates the target after the last solve. This
scheduling API is not part of MJX's separate pure functional rollout interface.

A backend without `tick_scheduled_targets` rejects nonzero latency by default. To allow
an approximation pass `fallback_policy={"*": {"actuator.command_latency": ["step_quantized"]}}`
to `make_env`. Native scheduling still takes precedence. The fallback rounds the requested
seconds **including jitter** to the nearest control boundary (ties up), with at most half
a control interval of error. The build report marks this as `approximated`.

The node collects one write per actuator per control interval, **after** joint action
mapping, gripper scaling or IK. It requires client-side controllers, canonical joint
actuators and one update per control step. Overlapping writes, tendon-only drives,
host-placed controllers and faster update nodes are not supported. For a hosted world
the scheduled writes travel in the fused interval RPC; state reads do not apply them early.
See [recording and replay](../guides/recording.md#command-latency).

For a custom control loop, ordinary `set_actuator_targets` writes remain immediate.
Instead, inside `with world.control_interval(ticks, dt):` and **before** the first tick,
call `world.stage_targets((entity, kind, actuator_ids), values, switch_tick=k)`, then
call `world.step()` exactly `ticks` times. Both arrays have shape `(num_envs, len(actuator_ids))`.
Integer entries of `k` range from 0 (before the first tick) through `ticks` (after the
last, before the next interval). Stage each actuator only once.

## Gravity feedforward for joint targets

```python
arm = ActuatorTargetNode(world, "arm", "robot", joints=["shoulder", "elbow"],
                         kind="position", gravity_compensation=1.0)
```

`gravity_compensation` is a finite nonnegative scale. The default `0.` leaves the servo unchanged. At `1.` the controller counters the gravity load of the selected joints' articulated subtrees, including attached tools but not grasped objects. A smaller or larger scale models under- or over-compensation. Each control interval samples the current configuration and masses per environment and adds that effort to the servo **before** force limits. The target and its limits are unchanged. Gravity remains active elsewhere; this is not `RobotSpec.disable_gravity`.

Local MuJoCo CPU uses inverse dynamics at zero velocity and acceleration, then writes the actuator's affine bias. Body `gravcomp` routed through `actuatorgravcomp` would affect unselected ancestors and bypass individual actuator force limits. Genesis projects link weights onto the joint axes and updates the constant term of the native PD bias. For velocity commands it uses PD mode with zero position gain because velocity-only mode ignores that term (last checked on Genesis 1.5).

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

Genesis and the Isaac family offer native IK as an opt-in with `solver="native"`. Hosted Genesis requires `solver="portable"`. To use a custom solver, pass a `Solver` instance directly. See [End-effector control](../guides/eef-control.md#solvers) for the current-first solve and rate-limited home retry.

## Warm start as L1 state

The generic controller keeps the last commanded joint solution as a fallback, exposed as optional L1 state at `state[entity]["controller"][node_name]` on backends that implement the helper hooks (the reference and MuJoCo backends do). Recording and restoring L1 state therefore resumes control exactly. See [Writing a backend plugin](../guides/writing-a-backend.md#controller-state) for the hooks.

## Learn more

- [End-effector control](../guides/eef-control.md): a runnable FR3 example on MuJoCo.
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
