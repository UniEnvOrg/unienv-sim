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

PyRoki uses the GPU when JAX selects an available GPU device. If it runs on CPU, it still solves batches with PyRoki and emits `IKCPUWarning` once per process. For NVIDIA acceleration, install `"jax[cuda12]<0.12.2"` (or the extra matching your CUDA version; PyRoki does not import with JAX 0.12.2 yet) and make the device visible to JAX. Before loading solver dependencies, portable IK defaults `XLA_PYTHON_CLIENT_PREALLOCATE` to `false` without overriding an explicit value. An existing GPU client cannot be reconfigured; set the variable before the first JAX GPU operation if your application uses JAX directly.

**Long CPU IK runs usually need no memory tuning.** In the [GoTo benchmark](../design/reference-policy-benchmarks.md#memory) at N=1,024, RSS growth during batched IK plateaued at about 90 MiB. On glibc, starting Python with `MALLOC_ARENA_MAX=2` flattened the rise but raised the post-warm-up baseline by about 320 MiB. Median tick time changed little (270.8 → 270.3 ms). Check absolute RSS before opting in.

Both solvers bound the solution by joint limits intersected with the position actuators' control ranges. They try the current joints first, evaluate the clamped result with forward kinematics, then retry just the failed rows from the authored `home` keyframe (or the default joint coordinates). If neither seed converges, the lower-residual result wins, with ties favoring the current-seeded result. The checkpointed previous command remains a fallback if it improves on both failed attempts. A home-seeded solution can be on a different arm configuration: when no `max_joint_speed` is set, commands from that retry are limited from the previous actuator target using the authored arm joint velocity limits (fallback: 1 rad/s for angular joints or 0.1 m/s for slides). Other pose commands and gripper commands are unchanged by this retry cap.

Use `solver="native"` to opt into local Genesis or Isaac IK. Native Genesis uses the same current-first home retry; its current-seeded attempt can still stall against joint limits. Hosted Genesis rejects native IK with `IKUnavailableError`; use `solver="portable"` on the client. `unreachable` means the commanded result misses 1 mm or 0.01 rad, not that the pose is globally infeasible. This diagnostic can be true during a rate-limited move. Portable IK does not avoid collisions.

## Joints the controller drives

By default the controller drives the position-actuated movable ancestors of the requested links, minus the gripper joints, and commands their actuators in canonical actuator order. Pass `joints=[...]` to choose a subset. Every controlled joint must be scalar and have a position actuator.

## Command authored actuators by name

`Asset.actuators(ref_or_loaded_asset)` returns a read-only sequence of authored
command fields and any known importer omissions in `.omissions`. A discovered
drive is not necessarily supported on the chosen backend. A bare URDF can
have movable joints and readable joint state but no authored actions. Joint
position, velocity, and effort limits do not create a motor. If the URDF has
unread `<transmission>` or `<ros2_control>` declarations, `.omissions` reports
those separately; they are not usable drives. To add a simulator drive on
purpose, configure it on the scene entity (for example,
`RobotSpec(..., overrides=AssetOverrides(actuators={"hinge":
ActuatorOverride(kind="position", kp=20, kd=1)}))`), not by passing a joint name
to a controller. Neither `joints=` nor `actuators=` creates a servo.

To select an existing drive, use its exact name with `ActuatorTargetNode` and
inspect the compiled fields before designing the policy:

```python
from unienv_sim import Asset
from unienv_sim.nodes import ActuatorTargetNode

for drive in Asset.actuators(shadow_hand_asset):
    print(drive.name, drive.transmission, drive.units, drive.physical_range)

node = ActuatorTargetNode(world, "finger_targets", "hand",
                          actuators=["rh_A_MFJ0", "rh_A_FFJ0"], kind="position")
# After the environment builds the world and binds nodes:
print(node.action_space.shape, node.action_fields, node.binding_report)
```

This gives two columns in the listed order, one per drive, for each batch row.
Shadow's fixed tendons are angle sums: `rh_A_FFJ0` commands
`x = gear × (rh_FFJ2 + rh_FFJ1)` in actuator-space radians, within 0–3.1415 rad.
A target of 1 rad requests a total of 1; it does not prescribe half to each
joint. A blocked joint can leave the other to take up the difference. These are
setpoints to the existing native servos, not an extra position loop. The direct
joint path uses the existing joint-space commands and accounts for signed gear
when interpreting the authored native range. `normalized=True` requires finite
bounds and exposes `[-1, 1]` separately from each physical range; unbounded
channels are not assigned finite bounds. Policy actions are clipped to the
advertised space. An omitted action leaves fixed-sum controls unchanged;
ordinary typed drives retain legacy hold/zero behavior. Named action groups for
position, velocity, and effort are separate nodes; different kinds cannot share
one node's columns.

Named binding currently supports direct scalar drives and exact fixed-sum
position servos on local or hosted CPU MuJoCo, for non-slot entities. Binding
checks that the native actuator has one control input and that its compiled
signature and drive law match the target kind. For example, pressure is not
joint effort, and a passive motor has no action column. A sampled actuator
`ctrl_range` on a selected joint is refused in both absolute and normalized named
mode: one action space cannot report the changing native limits. Use a static
range for named actions, or use the legacy joint target interface and let MuJoCo
clamp controls to each row's sampled range. Fixed sums require native MJCF and
no instance scaling. No named delta or joint-speed limit
is provided in this slice. Existing `joints=`, default selection, delta, and joint
rate limiter behavior are unchanged. Do not pass `joints=` and `actuators=` to the
same node. Fetch compiled fields/report again after a world rebuild.

Tetheria’s `right_index_A_tendon` is a spatial position drive. Its setpoint is
`x = gear × routed cable length`, in metres; with Tetheria’s unit gear, `0.08`
requests 8 cm. The range is `0.058520–0.110387 m`. With nonunit or negative gear,
`x` is not the bare cable length. The action field lists the ordered native
routing sites and wrapping geoms (with side sites where present), not joint
coefficients. The compiled check requires the unscaled canonical native MJCF of
a standalone non-slot asset and verifies the route and scalar servo. MuJoCo
keeps the source’s wrapping, passive springs, and equalities. A missing action
leaves the cable command unchanged.

This slice supports named sites and sphere/cylinder wraps. Unsupported routes
(e.g. pulleys) or non-position drives are omitted from discovery with a reason;
selecting one refuses. Portable exporters report the omitted tendon drives.
Other backends do not gain a mapping or an approximation from this metadata.

## A gripper without an arm

Use the asset-library mount part `robots/parts/mounts/floating_6dof` as the root of a `Composition`, and attach the EEF’s `mount` to its `child` frame. Place the composed robot with `RobotSpec(..., base_pose=..., fixed_base=True)`. The stage has no visual or collision geometry. Its six moving links have small positive mass and inertia, so the joint drives, downstream payload, and contact forces are simulated normally.

Command the position actuators `x`, `y`, `z` (metres in the base frame) and `roll`, `pitch`, `yaw` (radians about successive **local** X, Y, and Z axes), or use `EEFPoseController` on the mounted EEF’s TCP. The authored travel is ±0.5 m on each linear axis, ±π on roll and yaw, and ±1.45 rad on pitch, inside the Euler singularities. For a different payload or timestep, retune the native defaults with `AssetOverrides` just as you would for an arm.

## Measurements

[Control Validation](../design/control-validation.md) reports tracking of circles, lines and orientation sweeps on the reference backend and on MuJoCo with PD, gravity and contacts, for the FR3 and other arms and hands, with the commands to reproduce them. The conformance kit runs the same contract and a short tracking probe on every physics backend.
