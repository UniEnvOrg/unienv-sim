# Nodes and Components

Observations, actions and tasks are UniEnv `WorldNode`s. UniEnv Sim splits them in two kinds:

- **Generic nodes** are written once against the `SimWorld` interface. They are views over `world.state()` and never call a simulator, so they work on every backend as soon as its world does.
- **Components** are features only a backend can produce (contacts, IMUs, body property randomization, ...). Each is a versioned contract, implemented per backend, and present only where the backend declares it. A missing feature is a missing component at composition time, not a stub that raises at run time.

`make_env(world, nodes)` composes them into a UniEnv `WorldEnv` at the scene's control rate.

For construction-time edits, see [Scene Composition](scene-composition.md). Sensor nodes and their native overrides are covered in [Sensor Nodes](sensors.md).

## Debug mode

Use `make_world(..., debug=True)` to reject non-finite joint, named and end-effector
commands before mapping them. On MJWarp and MJX-Warp this also enables solver
checks unless you explicitly set `options={"adapter": {"debug_checks": False}}`.
These checks can synchronize the GPU, so they are off by default. Existing
host-side checks still run in either mode.

Set `UNIENV_SIM_DEBUG=1` (also `true` or `yes`, case-insensitive) to enable checks
for all new worlds. An explicit `debug=False` or `debug=True` overrides the
variable. Inspect `world.debug` or `world.build_report()["debug"]` to see the
setting. For hosted physics, the client checks actions and the host reads its
own `UNIENV_SIM_DEBUG` for solver checks.

## Generic nodes

All in `unienv_sim.nodes`:

| Node | Kind | Keys / action | Metadata |
| --- | --- | --- | --- |
| `JointStateNode(world, name, entity, joints=None)` | observation | `joint_position`, `joint_velocity` | joint names, slices and units; `joints` selects by name or regex |
| `LinkPoseNode(world, name, entity, links, frame="world")` | observation | `position` (N, L, 3), `orientation` (N, L, 4) | `frame` (`"world"` or `"base"`), `rotation="quat_wxyz"`; links or IR frames (sites) |
| `RootPoseNode(world, name, entity)` | observation | `pose` (N, 7), `twist` (N, 6) | world frame |
| `ActuatorTargetNode(world, name, entity, joints=None, kind="position", mode="absolute", normalized=False)` | action | (N, A) joint targets | `action_metadata(control="joint", mode, target, actuator_names, ...)` |
| `CameraNode(world, name, camera, outputs=None)` | observation | the camera's outputs | renderer, intrinsics, `camera_frame="opencv"`, segmentation `labels` |
| `TaskNode(world, name="task", success_terminates=True, max_episode_steps=None)` | reward / termination / success | `info["success"]` | subclass and implement `evaluate(state)` |

The end-effector controller is a generic node too; see [Controllers](controllers.md).

`ActuatorTargetNode` details: `"delta"` mode is relative to the current joint positions (position targets) or velocities; `normalized=True` maps `[-1, 1]` linearly onto the finite target limits, which are the intersection of joint limits and actuator control ranges. Passing `None` as the action holds the current position (position targets) or commands zero.

## How `make_env` composes nodes

- Each node's observation is nested under the node's name, and so are actions and `info`. With **one** observation node, the observation is that node's value directly; with **one** action node, `env.step` takes that node's action directly. This is UniEnv's `CombinedWorldNode` convention. Use `make_env(..., direct_return=False)` to keep the node name even with one contributor.
- Spaces are available when `make_env` returns: construction builds the scene and runs the node setup hooks without reading observations.
- A node with a slower `control_timestep` than the scene is rejected; the scene's `control_dt` is the env's rate.
- At most one `TaskNode` may be composed. Its `info["success"]`, a boolean of shape `(N,)`, is promoted to the top level of the env's `info`.
- A node that declares `backends = {...}` is only accepted on those backends: with `required = True` (the default) it is an error elsewhere, with `required = False` it is skipped.

## Tasks and success

A task is one node that owns reward, termination, truncation and success:

```text
class MyTask(TaskNode):
    def evaluate(self, state) -> TaskSignals:
        ...
        return TaskSignals(reward=..., terminated=..., success=..., info=None)   # each (N,)
```

`evaluate` receives the world's state dictionary after each step (and after a reset). Success is **separate from termination**: an episode can end without success, and a task may keep running after success. `success_terminates=True` (the default) makes success also terminate; `max_episode_steps` sets truncation. [Getting Started](../getting-started.md) shows a complete task on both backends.

## Overrides of generic nodes

A backend can replace a generic node with a native version for speed, registered under `PhysicsRole.overrides` (for example `{"LinkPose": "my_backend.nodes:FastLinkPose"}`) or under the `"<backend>:<Kind>"` key of the `unienv_sim.components` entry-point group. Constructing the generic class returns the override automatically; `impl="generic"` forces the generic version, which helps when debugging a mismatch. Override kinds on `main`: `JointState`, `LinkPose`, `RootPose`, `ActuatorTarget`, `EEFPoseController`. MuJoCo Warp registers native `LinkPose` and `JointState` overrides that read its GPU arrays directly, and Genesis registers a native `EEFPoseController` (batched Genesis IK).

## Components

Contracts are in `unienv_sim.components`:

| Component | Role | Contract |
| --- | --- | --- |
| `Contact` (1.1) | physics | Observation `net_force` (N, B, 3) per selected body, world frame; NaN until the first physics step after a build, reset or state write |
| `IMU` | physics | `lin_acc`, `ang_vel`, `quat` of a frame |
| `BodyProperties` | physics | `get(entity, prop)` / `set(entity, prop, values)` for `mass`, `friction`, `restitution`, per canonical body |
| `SurfaceVelocity` (1.0) | physics | `get(mask=None)` / `set(velocity, mask=None)` for belts and turntables on fixed colliders |
| `Deformables` | physics | Material parameters of deformable entities at run time |
| `Particles` | physics | Emitting particles within a fixed capacity |
| `VisualMaterials` | render | Per-environment material and texture changes |

`Contact(..., partner=("floor", None))` measures only the force exerted by `floor` on the observed bodies.
Use `("floor", ["base"])` to select exact canonical body names instead of the whole entity. Omit `partner`
for the total force. The filter binds at build time, does not affect collisions, and does not filter optional
contact points. A solved pair that does not touch contributes exactly zero; before a solve the sample is NaN.
The `contact_partner_filter` capability applies to two **distinct ordinary rigid entities**. Every
adapter rejects a slot or slot choice at either endpoint, regardless of slot mode. This is an
`adapter_refusal` tracked for T2 grasp tasks, not an upstream engine limitation. See the
[support matrix](../backends/support-matrix.md) for other solver limits.

Whether body-property edits may differ per environment is the `body_properties_per_env` capability.
`resolve_component(backend, kind)` imports only the selected implementation and checks its contract version:

```python
--8<-- "examples/components.py"
```

Output:

```text
Contact 1.1
after reset: [[nan nan nan]]
resting:     [[0.   0.   1.96]]
mass: [0.2 0.2]
mass: [0.2 0.5]
ValueError: Backend 'reference' does not provide component 'Contact'
```

A third party can provide a component for a backend it doesn't own, under the `"<backend>:<Kind>"` key of the `unienv_sim.components` entry-point group. When two packages provide the same key, resolution is an error until the user picks one with `impl=` or in `unienv_sim.toml`; see [Plugins](plugins.md).

### Belts and turntables

Declare a surface **before building** the world. For example, given a fixed object
named `belt` with a payload resting on it:

```python
from unienv_sim.plugins import resolve_component

SurfaceVelocity = resolve_component(world, "SurfaceVelocity")
belt = SurfaceVelocity(world, "drive", "belt", velocity=[.5, 0, 0, 0, 0, 0])
# After the usual world build, switch to a turntable at 1 rad/s about link Z.
belt.set([0, 0, 0, 0, 0, 1])
```

`geoms=None` selects all canonical colliders; pass e.g. `geoms=["top"]` to
select by name. Use fixed links on ordinary rigid entities, not moving links,
slots or slot choices. A payload can itself be a slot. Values broadcast to
`(n, G, 6)`: selected environments in order, selected colliders, then linear
(m/s) and angular (rad/s) velocity **in each link's axes about its origin**.
A point at offset `r` moves at `v + ω × r`. `get(mask)` returns the same layout.
The next physics tick uses the new value. `reset(mask=...)` restores the
constructor value (default zero) in those rows. Pose writes and portable state
restores keep the setting; native checkpoints include it where supported.

The surface moves through friction, not a pose update: the carrier stays still
and `state()` reports zero twist. A frictionless (`condim=1`) contact supplies
no traction. At equal geom priority MuJoCo takes the larger sliding friction
coefficient, so a belt at 1 and box at 0.5 slide with coefficient 1.

| Physics backend | Support |
| --- | --- |
| MuJoCo, MJWarp | Per collider, including different values per environment. |
| MJX | `impl="warp"` only; the JAX solver ignores surface velocities. |
| Isaac Lab Newton | MJWarp solver with MuJoCo contacts. Select all colliders of one fixed mocap root, no welded children. One twist per body: `(6,)`, `(n, 6)` or `(n, 1, 6)`, not a longer collider axis. |
| OvPhysX, Genesis | Unavailable; component resolution fails at composition. |

### Suction cups

Use `Suction` to pick up free, single-link rigid objects with a **soft weld**.
MuJoCo, MJWarp and Isaac Lab Newton (rigid MJWarp solver with MuJoCo contacts)
support it. Install `unienv-sim[sensors]` for the collision rays, including on
CPU. Bind the cup **before building** the world. For example, for a tool with
its lip 65 mm below the `carriage` link origin:

```python
from unienv_sim import Pose
from unienv_sim.plugins import resolve_component

Suction = resolve_component(world, "Suction")
cup = Suction(world, "cup", "tool", "carriage", ["parcel", "parts_slot"],
              pose=Pose((0., 0., -.065), (0., 1., 0., 0.)), radius=.015,
              max_pull=50., max_shear=20., max_torque=2.)
# After build/reset, with the cup against a candidate:
cup.set(True)
world.step()
held = cup.attached   # 0 = parcel, 1 = parts_slot, -1 = empty
loads = cup.load      # columns: pull (N), shear (N), torque (N·m)
cup.set(False)        # release before the next solve
```

`pose` is the lip centre in **tool link** coordinates; local +Z points out of
the cup towards the payload. Choose positive limits for the actual cup. Multiple
cups on one tool are separate components; the solver determines load sharing.
A park slot contributes one candidate per choice, but only the active choice
can seal. Name the slot, not its individual choices. Reload slots, articulated,
fixed and deformable payloads are unsupported. Genesis, OvPhysX and MJX do not
provide this component.

- At the start of each control tick, an enabled empty cup tests nine rays (centre
  and eight rim points) against **only** candidate collision geometry. Provide
  explicit convex pieces, not a request for runtime convex decomposition. All
  rays must hit the same body, with facing normals within `normal_angle` (15°)
  of the opposing axis and the centre normal. Every signed gap must be between
  `-max_overlap` (−1 mm) and `gap` (4 mm). Back off if pressed too deeply.
- The weld keeps the measured orientation. Its target shifts along the cup axis
  only if needed to give the closest sample `standoff` (1 mm) clearance. There
  is no teleport or collision suppression. Unsampled protrusions and support
  contacts can still affect the reaction.
- The **last solver substep** of each control tick supplies the weld reaction at
  the cup centre. Compression does not count towards pull. Exceeding any limit
  releases immediately; a shorter peak inside the tick can be missed. Outside
  a control interval each `world.step()` is one tick. A command left on retries
  the seal on the next tick. `set(on, mask=...)` selects rows. `get_observation()`
  returns `attached` (n,) and `load` (n, 3); load is zero while detached.
- Reset clears the command and attachment in the selected rows. A pose or joint
  position write to the tool or held object, a choice write to its slot, a reload
  or a portable state restore releases the seal. A native checkpoint preserves
  the command, attachment, weld target and load, including on masked restores.

## Solved geom pairs

Use the `contact_pairs` physics capability when you need to know **which collision
geoms touched**, rather than the net force on a body. Opt in before building a
world. The default (`None`) allocates no pair buffers and adds no key to the
scene document. For example, given a `scene`:

```python
from dataclasses import replace
from unienv_sim import ContactPairsSpec, make_world

scene = replace(scene, contact_pairs=ContactPairsSpec(capacity=512, union=True))
world = make_world(scene, physics="mujoco", render=False)
try:
    world.reload()
    world.reload_stage2()
    world.after_reload()
    names = world.contact_pair_names
    world.step()
    r = world.contact_pairs()
    for j in range(int(r.count[0])):
        print(names[int(r.a[0, j])], names[int(r.b[0, j])], r.normal_force[0, j])
finally:
    world.close()
```

Supported locally on `mujoco` (CPU), `mjwarp` (CUDA), and `isaaclab-newton`
(verified rigid CUDA MJWarp solver, `newton_contact_pipeline="mujoco"`).
Other physics providers refuse the request. In particular, the Newton contact
conversion pipeline can silently clamp results, so it is not supported. No
`Contact` sensor is required. Asking a world built without this option for pairs
or names raises `RuntimeError`.

`contact_pair_names` is a stable tuple of canonical `(entity, link, geom)` names.
On CPU MuJoCo and standalone MJWarp, each scene flex contributes one
`(entity, "surface", "surface")` entry. All solved points on a towel against the
same finger collider or tabletop contribute to one pair force. A flex contacting
itself yields `a == b` with the deepest point's native normal. The two engines can
emit different numbers of points for the same cloth; compare force, not count.
Convex decomposition pieces share their parent collision geom. An unresolved
collider gets `(entity_or_"?", "?", native_label)` and a build warning.
`world.contact_pairs(*, clear_union=True, refresh=None)` returns a `ContactPairsReading` with
owned NumPy arrays on CPU or torch tensors on the CUDA device. By default
`r.solved` is `True` (a scalar flag, not a row-validity mask). The snapshot is
the contacts of the last solver substep, computed at that substep's **start
state**, before integration, just like CPU MuJoCo `d.contact` after `mj_step`.
Only contacts included in the solve (`efc_address >= 0`) count. With N environments
and capacity C, per row:

| Field | Shape | Meaning |
|---|---|---|
| `valid` | N | False after build, reset or state write until stepped; affected rows have empty snapshot and union |
| `count`, `overflow` | N | Number of stored pairs and number of additional distinct pairs that did not fit |
| `a`, `b` | N × C | int32 indices into names, `a <= b`, sorted by `(a, b)`; unused: −1 |
| `dist`, `normal` | N × C, N × C × 3 | Minimum signed distance in m (negative penetration); deepest point's world normal from a to b; unused: NaN |
| `normal_force`, `points` | N × C | Sum of normal force magnitudes in N and number of contact points; unused: zero |
| `skipped_flex` | N | Solved points omitted because a flex endpoint had no scene binding |
| `native_overflow` | N | Native capacity reached or exceeded; even stored pairs may be incomplete |
| `solver_warnings`, `solver_warnings_cumulative` | N | int32 solver warning flags, new since last solved read and cumulative since row reset (both zero on CPU) |

By default `r.union` has the same fields except `valid` and solver warning flags, for all `r.union_steps`
solver substeps per row since the previous clear. It keeps each pair's minimum
distance (with that sample's normal and point count), maximum summed normal
force, cumulative skipped points and any native overflow. Read once per control
tick to catch touches that ended before the final substep. `clear_union=False`
peeks without clearing. With `union=False`, `union` and `union_steps` are `None`.
Set `ContactPairsSpec(union_forces=False)` to omit union force tracking: populated
`r.union.normal_force` entries are NaN, but the ordinary snapshot still reports
forces. The default is `True`.

Use `world.contact_pairs(refresh="collision")` to query the **current** poses,
including immediately after reset or a state write. This runs position forward
on scratch data. It builds constraints (active means `efc_address >= 0`) but
neither solves nor integrates. The result has `solved=False`, all rows valid,
and NaN snapshot forces for populated pairs. It returns a copy of any existing
union, ignores `clear_union`, and leaves the last solved reading unchanged.

On `mjwarp` and Newton, MJWarp `OverflowType.ITERATIONS` and `LS_ITERATIONS` are solver
warnings, **not** capacity overflows. The reading reports each solver bit only
once per episode, even if it fires again. Every solved read consumes the new
bits (even with `clear_union=False`); collision refresh only peeks. A masked
reset clears the selected rows' history and baselines the engine's sticky flags
without modifying them. A bit still set at reset cannot be detected again until
MJWarp clears it and a new rising edge is observed.

All other bits, including unknown ones, signal native overflow on a rising
edge. Without `OverflowType`, every nonzero flag signals overflow. The
following direct checks also signal overflow **every time** a limit is
reached, even while the corresponding bit stays set:

| MJWarp limit | Direct check | Affected rows |
| --- | --- | --- |
| Broadphase candidates | `ncollision >= naconmax` | All (shared pool) |
| Narrowphase contacts | `nacon >= naconmax` | All (shared pool) |
| Constraint rows | `nefc >= njmax` | Per world |
| Other limits, including CCD | None (flag only) | As flagged |

Check overflow on both tables. By default, the world accumulates overflow flags
on the device and warns at the next reset (including a masked reset), reload or
close. With [debug mode](#debug-mode), it checks on every read instead, which
may synchronize the GPU. Both modes warn once per kind of overflow per build;
the flags on each reading are unchanged. Increase `ContactPairsSpec.capacity`
for canonical overflow (the first C sorted pairs were retained). For native
overflow, increase `nconmax` or `njmax` on [standalone MJWarp](../backends/mujoco-warp.md#solver-capacity-and-overflow),
or `newton_contact_capacity` or `solver.njmax` on Newton. The native warning gives
the current budgets and suggests doubling them. Newton also checks usage once
after the first step. Stepping does not copy the contact tables back to the host.

## Native nodes

A node may be written for specific backends: it declares `backends = {"mujoco"}` and reads `world.native` (for MuJoCo, the `MjModel` and the per-env `MjData` tuple). `make_env` accepts it only on matching backends (the physics backend or any of the world's renderers). Mark looks-only nodes `required = False` so tasks stay portable where they are skipped.
