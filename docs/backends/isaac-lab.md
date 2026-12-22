# Isaac Lab 3

For native settings, see the generated [PhysX / Kit](native-options/isaaclab.md), [Newton](native-options/isaaclab-newton.md), and [OvPhysX](native-options/ovphysx.md) option reference. The Newton adapter requires `solver.update_data_interval=1` so indexed state writes take effect on the next step. Leave `solver.disable_sensors=false` when using a native IMU or joint wrench; both need quantities computed by the solver.

`unienv-sim-isaaclab` registers three stateful, CUDA-batched backends. They
share the portable scene and state contracts but use different runtimes:

| Physics backend | Native solver | Default renderer | Runtime |
| --- | --- | --- | --- |
| `isaaclab` | PhysX | `isaaclab.rtx` | Isaac Sim / Omniverse Kit |
| `ovphysx` | OvPhysX | `ovphysx.ovrtx` | Kit-less |
| `isaaclab-newton` | Newton with MuJoCo Warp (rigid-only) or MJWarp + experimental VBD proxy (mixed scenes) | `isaaclab-newton.ovrtx` | Kit-less; Warp and experimental OptiX are opt-in |

Install Isaac Lab 3 in its own Python 3.12 environment. The Kit wheel and
its dependency resolver options differ from the kit-less install; see the
package's README for commands, NVIDIA's EULA setting and pinned versions.

The [support matrix](support-matrix.md) is the source for capability and
verification status. Use [remote hosting](../guides/remote-hosting.md) when
pairing RTX with a physics runtime that cannot share the Kit process.

The package's [validation guide](https://github.com/UniEnvOrg/unienv-sim/blob/main/packages/unienv-sim-isaaclab/VALIDATION.md)
shows how to reproduce the checks with a separate CPU MuJoCo drift anchor.

## Newton: USD assets before world creation

In a Kit-less process, UniEnv Sim registers Newton's USD schemas before its
first USD load or conversion. If you updated an editable checkout, refresh
its plugin entry points from the repository root using the dedicated Newton
environment, then restart Python:

```sh
python -m pip install --no-deps -e ./packages/unienv-sim-isaaclab
```

Without this refresh, registration still occurs during Newton world setup.
If you open a stage directly with `pxr` or another USD loader, call
`unienv_sim_isaaclab.prepare_newton_assets()` **before** opening it, or
initialize the Newton world first. Once OpenUSD has initialized its schema
registry without `NewtonMimicAPI`, a later registration cannot restore
joint couplings in that process. Restart Python and register first.

## PhysX: contact distance for loose convex props

`isaaclab` (Kit) defaults to a **2 mm minimum contact offset**. `ovphysx`
defaults to **0 (off)**. The floor applies to free rigid bodies
whose enabled colliders are all `convexHull` meshes, boxes, spheres,
capsules or cylinders. This lets PhysX generate contacts earlier. It never
lowers a native offset or changes the rest offset. The whole view is skipped
if any collider authors a contact offset, any enabled shape is unsupported,
or the native count differs from the total number of collision prims.
Disabled colliders may occupy native slots; these get the same floor but
remain disabled. USD order need not be cooked shape order. Fixed bodies,
articulations and Newton are unaffected.

Set `options={"convex_contact_offset_floor": 0}` to keep native offsets,
or supply a nonnegative distance in metres. To opt in on OvPhysX, set
`options={"convex_contact_offset_floor": 0.002}`. The effective setting is in
`world.build_report()["native_options"]["physics"]["effective"]`. In that
same section `convex_contact_offset_coverage` reports `applied_count`,
`applied` (names) and `skipped` (name → first reason), counting each free
rigid body once across all clones. `disabled` indicates a zero floor;
`already_at_floor` means no write was needed. Both adapters apply the
floor once, after initialization and before stepping.

More candidate contacts can cost throughput. At N=16 and 5 ms across 15
rooms, the largest slowdowns with a 2 mm floor were `kitchen_2@0.5.0` in Kit (55.8 to 48.3
steps/s, −13.5%) and `office_2@0.5.0` in OvPhysX (77.4 to 69.4, −10.4%).
In Kit, `office_2` went from about 514 to 712 narrow-phase pairs per step
(−11.6% throughput; −14.3% in an earlier hulls-only run). Set the floor
to 0 to opt out of this tradeoff.

With native offsets at 5 ms, dropping the A01 mug 120 mm in `kitchen_0@0.4.0`
produced the first contact at 5.72 mm penetration. The mug tipped in Kit
and slid 78 mm in OvPhysX. With a 2 mm floor, both generate contact at 2.01 mm
separation; the mug finishes upright within 0.03 mm of its original height
and 0.12 mm horizontally.

The same 2 mm floor can worsen rest drift. In `dining_2@0.3.0` at 5 ms
(N=16), `bowl_1` on a fixed-base articulated dresser crept up to 12.54 mm
in OvPhysX and was still moving in every clone at 20 s. With native offsets
it settled within 2.25 mm. In Kit, drift with the floor reached 5.00 mm
but settled by about 8.5 s. This is why OvPhysX keeps native offsets by default.

**This is not continuous collision detection.**
At 5 ms in Kit, drops onto fixed-base articulations such as drawer cabinets
can still penetrate and bounce at every offset tested; with the 2 mm floor
the A01 mug landed cleanly in 16/16 trials on an identical static box versus
8/16 on the cabinet, improving to 14/16 on the cabinet at 2.5 ms.
For drop-heavy tasks try `options={"timestep": 0.0025}` and verify
representative drops. With native offsets, halving the step improved the
A01 result from 7/16 to 12/16 trials (60–300 mm, four phases per height),
not a guarantee. For a 5 ms control period, take two physics steps if
calling `world.step()` directly.

## Dense Newton rigid scenes

The default pipeline (`newton_contact_pipeline="mujoco"`) uses MuJoCo Warp
for contact generation. For two or more rigid assets with at least 128
collision shapes in total, the adapter requests `solver.enable_multiccd=true`,
`nconmax=256` and `njmax=1024` per environment. This is headroom, not a
worst-case bound. Specifying **any** of the three keys opts out of this
dense-scene heuristic.

The heuristic does **not** apply to slots, deformables or Newton-generated
contacts. For rigid slots, opt in to multiCCD explicitly and set `nconmax`
and `njmax` for the largest active contact set. Park and reload build
different sets of choices, so catalogue size is not a reliable guide.
Mixed rigid/VBD scenes can opt in on the rigid solver. Pure deformable
scenes have no MJWarp entry and reject `solver` overrides. Inspect
`build_report()["native_options"]["physics"]["effective"]["solver"]` when a
rigid solver is present. Additional contact rows cost GPU memory.

On the 2026-12-12.32 `dining_0` layout, the native 300-row default overflowed
103 times in 500 steps at N=16. A 12 cm plate drop at N=1 produced a non-finite
pose. With the new defaults neither batch overflowed and the dropped plate
settled within 0.1 mm of its original height. Increasing the budget alone
is not a cure for single-point contact drift: multiple-contact convex collision
also helps stabilize planar supports.

### Newton control intervals

During `env.step()` the Newton adapter submits changed actuator targets on
*their physics tick*, including delayed command switches. Native drives
consume persistent targets. Explicit feedback drives still compute each
tick. The solver, contact sensors, contact union and speed clamp run at the
original physics cadence.

Lab asset updates for otherwise unread rigid bodies can be batched inside a
control interval. The adapter updates the asset before reading or writing
its data, and updates on the final two ticks to retain last-tick velocity
differences at the boundary. IMU mounts and speed-clamped articulations
update every tick. If using raw Lab assets for per-tick accelerations or
external wrenches, obtain `world.native_assets` **before** the interval.
This opts the built world back into per-tick writes and updates until the
assets are rebuilt. First acquiring the handle midway through an interval
can only give the average acceleration since the previous asset update.

### Collisions between fixed bodies

On `isaaclab-newton`, fixed props can be kinematic free bodies instead of
world welds. A bolted bracket overlapping the fixed base of a robot would
then generate contacts. Before model finalization the adapter excludes
collisions between distinct immovable weld groups in each world. These
include static geometry, world-welded bases, locked kinematic bodies and
links connected to them by fixed joints. A moving arm can still touch a
fixed bracket, and a dynamic object can still rest on a fixed table.

The filters are on the Newton model, not on the contact readback. They
apply to both collision pipelines and the sidecar. In `build_report()`
under `native_options.physics.effective`, `newton_immovable_pair_count`
counts filtered body pairs and `newton_immovable_shape_pair_count` counts
the corresponding shape pairs, both per template, not multiplied by the
number of clones. The template includes global shapes as well as local
ones, so a shared ground plane is filtered against each clone's locked
props. Pairs already welded together are not counted.

### Convex support and collider parameters

Single-hull objects can sink about **9 mm** on flat supports without
multiCCD. With multiCCD, use a solver step of **2.5 ms or less**: at 2.5 ms
median penetration fell to about **0.3 mm** in the park-slot study below.
At 5 ms the median also improved, but fewer objects settled. The pose with
the largest late root-z excursion reached about 5 mm penetration; the maximum
across all poses and steps was 6.20 mm. The adapter warns once per world if
multiCCD is enabled with `timestep / num_substeps` above 2.5 ms. For example:

```python
world = make_world(scene, physics="isaaclab-newton",
                   options={"timestep": 0.0025, "solver": {"enable_multiccd": True}})
```

The study used the 48-vertex `kitchen_0` kettle bottom (1 kg), two identical
park choices, a fixed box, and 200 starting poses for 2.5 s on Newton 1.6.1.
Seed 123 holds the active choices fixed; the two unseeded runs sampled them
independently. Penetration is the median final depth of the lowest vertex.
RMS and peak are deviations of each object's root z from its own final
0.5 s mean, shown as median / maximum across poses. Settled means staying
within ±0.1 mm of that mean through the end for at least 0.1 s. Time is the
median start of that interval **among settled poses only**. A deeply sunk
object can still count as settled.

| Step | Seed | multiCCD | Penetration (mm) | RMS (mm) | Peak (mm) | Settled / 200 | Time (s) |
|---|---|---|---:|---:|---:|---:|---:|
| 5 ms | 123 | off | 9.016 | 0.073 / 0.224 | 0.134 / 0.500 | 46 | 0.245 |
| 5 ms | 123 | on | 0.376 | 0.192 / 1.054 | 0.566 / 3.484 | 20 | 2.218 |
| 5 ms | random | off | 9.016 | 0.073 / 0.224 | 0.134 / 0.500 | 46 | 0.245 |
| 5 ms | random | on | 0.283 | 0.201 / 1.052 | 0.566 / 3.009 | 30 | 2.320 |
| 2.5 ms | 123 | off | 10.142 | 0.074 / 0.165 | 0.156 / 0.601 | 80 | 2.289 |
| 2.5 ms | 123 | on | 0.265 | 0.070 / 0.172 | 0.186 / 0.525 | 100 | 2.081 |

Without slots at 5 ms, the same hull went from 9.01 to 0.33 mm on Newton,
versus 8.87 to 0.22 mm on CPU MuJoCo 3.12 with matched settings. This is
not the distance-sign error discussed below. Study traces on the lab server:
`/mnt/datadrive/usd-contact/` (`jitter2.log`, `worst.png`, `*-slot-3.0.0.npz`).

For rigid colliders the USD exporter writes **non-default**
`ContactParams.backends["mujoco"]` values `solref`, `solimp`, `priority`,
`condim`, `gap`, `margin` and `solmix` on the collision prim. The bound
physics material uses the portable `ContactParams.friction` for sliding and
receives non-default torsional and rolling coefficients independently.
An exported `solref` takes precedence over the adapter's 20 ms restitution
approximation.

MJCF import records compiled values, including MuJoCo's built-in defaults.
The exporter deliberately omits default-valued native fields, even if
specified explicitly. This keeps Lab's own defaults: in particular, MJCF
`gap=0` leaves Lab's **0.01 m** gap in effect. The exporter does not request
full MuJoCo default parity. With MuJoCo's default reference safety
limit, use a physics step no greater than half the positive time constant
(e.g. ≤2 ms for `solref=[0.004, 1]`). This does not tune cloth or flex contacts.

Newton 1.6.1 can zero all margins for native contact generation when the model
contains a box, or a mesh with multiCCD enabled (Newton #2106). Newton 1.9
retains these margins, but unlike 1.6.1 ignores per-geom `solmix` with
MuJoCo 4.1. See the [upstream limitations](upstream/isaaclab-newton.yaml).
These extensions are for export to Newton; the USD-to-IR importer reads
standard material fields only.

### Newton timestep limitation for small props

At the default 5 ms physics step with `control_dt=0.005`, dense rooms can
still show contact jitter without any buffer overflow. In a 500-step,
16-environment run of `release/2026-12-12.32`, `bedroom_2` reached 3.80 mm
of book/dresser overlap. In `office_2` a mug drifted 7.36 mm and a separate
prop/desk contact reached 4.41 mm of overlap. These are maxima over sampled
poses and environments, using the canonical collision shapes. Results vary
between runs: `office_0` was borderline (4.97 mm drift, 5.36 mm in a repeat).

For more stable support contacts, opt into a **2.5 ms physics step**:

```python
world = make_world(scene, physics="isaaclab-newton", num_envs=16,
                   options={"timestep": 0.0025})
```

Keep the 5 ms control interval. When driving `world.step()` directly, run
it twice per interval. This is not a per-layout override or a change in the
default timestep. With the shorter step, all three rooms stayed below 3 mm
of overlap and 5 mm of drift in three equal-duration trials each.

| Room | 1 × 5 ms step | 2 × 2.5 ms steps | Cost ratio |
| --- | ---: | ---: | ---: |
| `bedroom_2` | 1.20 ms | 2.06 ms | 1.71× |
| `office_2` | 1.50 ms | 2.87 ms | 1.91× |
| `office_0` | 1.62 ms | 3.10 ms | 1.92× |

Times are median wall time per 5 ms of simulation for the whole batch on a
shared GeForce RTX 3080, N=16, no rendering, 500 control intervals per run.
The first ten intervals were excluded from timing, not from stability checks.


#### Lit room layouts (release/2026-12-13.71)

At 5 ms, the `0.3.0` bedrooms and `0.5.0` offices below exceeded the
3 mm contact-depth or 5 mm drift limits. At **2.5 ms all four passed**
the 500-step checks at both N=1 and N=16. These are sampled peak depths
and displacements in mm, not averages. Pairs are N=1 / N=16.

| Room | 5 ms contact depth | 5 ms paper drift | 2.5 ms max depth (both N) |
| --- | ---: | ---: | ---: |
| `bedroom_1` | book: 3.88 (N=16) | — | 0.44 |
| `bedroom_2` | book: 3.47 (N=16) | — | 0.34 |
| `office_0` | 5.95 / 6.40 | 5.03 / 5.20 | 0.78 |
| `office_2` | 7.44 / 10.63 | 6.51 / 9.58 | 0.64 |

At N=16 the `office_2` sliding case also moved 6.05 mm over one second
at 5 ms, versus 0.65 mm at 2.5 ms. Halving the step cost about twice as
much wall time per simulated second (median 2.03× at N=1, 1.94× at N=16).

The `0.5.0` kitchens showed a separate limitation in the release audit.
The kettle stays on the counter, but its switch exceeds the 0.05 rad
peak-to-peak hold limit at N=16 in all three rooms: 0.089 / 0.106 / 0.103 rad
for seeds 0 / 1 / 2 over one second at 5 ms. Neither 2.5 ms nor 1.25 ms
reliably fixes this.

#### Effect of matching MuJoCo joint stops

Matching MuJoCo's joint stops prevented the dish-dryer cover from diverging
but increased switch motion in all six kitchen runs. Intermittent support
contacts under the kettle base excite the passive switch; the switch itself
makes no contact. With the default `mujoco` contact pipeline at 5 ms, these
are peak-to-peak angles in radians over the last second of 500 steps
(Newton's generic stops → MJCF stops, worst clone):

| Room | N=1 | N=16 |
|---|---:|---:|
| `kitchen_0` | 0.0612 → 0.1097 | 0.0876 → 0.1189 |
| `kitchen_1` | 0.0475 → 0.0751 | 0.0948 → 0.2062 |
| `kitchen_2` | 0.0624 → 0.1458 | 0.1266 → 0.2362 |

`kitchen_1` at N=1 newly failed the 0.05 rad hold limit. At N=16 the
`office_2` sliding case went from 2.24 to 6.56 mm peak-to-peak. Across
15 rooms, the number passing the rest checks changed from 12 to 11 at N=1,
from 9 to 10 at N=16 and from 9 to 10 when both sizes had to pass.
Thin-prop contact failures vary between runs.

#### Cause of the kettle support losses

The support losses come from MJWarp 3.12, which Isaac Lab 3.0.0 pins
through Newton 1.6.1. At some nearly flush poses its box-to-convex-mesh
collision reports a small positive distance for a hull that overlaps the
counter top, so the contact gets no constraint row and no force for that
step. Contact capacity, pair filtering and the counter's shape are not
involved. On 200 identical saved poses of `kitchen_0`, MJWarp 3.12 got the
sign wrong 18 times (worst: 266 µm of overlap reported as 13 µm of
separation), with both Warp 1.17 and 1.19. MuJoCo CPU 3.12, MuJoCo CPU 4.1
and MJWarp 4.1 got all 200 right. A two-shape scene (a fixed box and the
kettle's 48-vertex bottom hull) shows the same error without Newton or
UniEnv.

Giving that one contact pair the MJCF exporter's `solref`/`solimp` kept the
free-running kettle steady, but only because it led the kettle through
different poses: it did not fix any of the 18 wrong distances. We do not
retune contacts, margins or capacity to work around this; recheck when
Isaac Lab supports a newer MJWarp.

### Opt-in Newton contact generation

**Keep the default for drops or impacts.** For resting scenes or controlled
manipulation without drops, `make_world(..., physics="isaaclab-newton",
options={"newton_contact_pipeline": "newton"})` selects Newton's collision
pipeline (`MJWarpSolverCfg.use_mujoco_contacts=False`). Both paths still
solve with MJWarp. For thin props in scenes that include impacts, the safer
fix is the native `"mujoco"` pipeline with `options={"timestep": 0.0025}`.

These paired 500-step trials on the 15 lit rooms at 5 ms (N=1 / N=16)
predate the change to MJCF stops:

| Measure | `"mujoco"` (default) | `"newton"` |
|---|---:|---:|
| Rooms passing rest | 12 / 9 | 14 / 14 |
| Peak kitchen switch excursion over 1 s | 0.127 rad | 0.00138 rad |
| Median paired step rate relative to default | 1× / 1× | 1.15× / 1.31× |
| 120 mm drops losing their support (N=1) | 0 / 15 | 4 / 15 |

Newton contacts stabilized the books and paper in all eight targeted cases
and the kettle switch in all kitchens. But the `office_0` sliding case moved
2.94 / 5.32 mm peak-to-peak. A dropped `office_1` mug reached **62 m/s**
even with an enlarged buffer and **no overflow diagnostic**. The comparison
used 1024 contacts per environment (2048 for kitchens) and four times as
many constraint rows on the alternate path, not the automatic sizes below.

With `"newton"`, the adapter budgets two contacts per IR collision shape,
rounded up to a multiple of 256 (minimum 256) **per environment**. This is
a heuristic, not a bound. `newton_contact_capacity` sets `solver.nconmax`
to a positive integer on either pipeline. On the native path this selects
manual sizing (set `solver.enable_multiccd` explicitly if needed). For
automatic Newton sizing or this override, `solver.njmax` defaults to four
rows per contact plus 300 for other constraints. Explicit native budgets
are respected; conflicting adapter and solver settings raise `ValueError`.
Setting only low-level `solver.use_mujoco_contacts=False` retains native sizing.

### Contact capacity and first-step diagnostics

On the verified rigid `"mujoco"` path, leaving both `newton_contact_capacity`
and `solver.nconmax` unset enables **initial-state sizing**. After Lab initializes
its solver, the adapter runs a position-only pass for world 0 at the authored
initial state (S0), before any episode-specific state writes. This uses scratch
MJWarp data for one world and never steps the live simulation. Broadphase
candidates (`ncollision`) and narrowphase contacts (`nacon`) are each limited
by `naconmax`. If `4 × max(ncollision, nacon)` exceeds the allocated per-world
budget, the adapter grows it to the next power of two covering that target.
The same rule applies to constraint rows unless `solver.njmax` was supplied.
The solver is rebuilt at most once, only when a budget grows, before binding
readers and capturing the CUDA graph. Neither budget shrinks. Setting either
contact capacity knob skips the probe and rebuild. The `"newton"` collision
pipeline retains the sizing described above and does not run the S0 probe.

Check `world.build_report()["native_options"]["physics"]["effective"]`:

- `newton_contact_capacity` is the live allocation per world on verified rigid
  MJWarp (the contact pool is shared across environments). The source in
  `newton_contact_capacity_source` is `upstream` for Lab's defaults, `static`
  for an adapter default, `auto_s0` after S0 growth, or `explicit` for a user
  contact budget. The nested `solver` reflects the final Lab configuration.
- `newton_contact_s0_peak`, `newton_collision_s0_peak` and
  `newton_constraint_s0_peak` count contacts, broadphase candidates and
  constraint rows in world 0, or are `None` when skipped.
  `newton_contact_probe_seconds`, `newton_contact_rebuilt` and
  `newton_contact_rebuild_seconds` report the work done at build; skipped
  work takes zero seconds.
- At the last substep of the first `world.step()` after build, a one-time
  device read records `newton_contact_first_step_peak` and
  `newton_constraint_first_step_peak`: the maximum stored contacts and
  constraint rows across worlds. `newton_collision_first_step_peak` records
  `ceil(ncollision / nworld)` because MJWarp exposes only a batch total for
  broadphase candidates. This is shared-pool usage in per-world units, not
  the busiest world's candidate count. These fields are `None` before that
  step and outside the verified rigid MJWarp path.
- The check uses the larger of the contact and candidate counts for the
  contact budget and the constraint count for `solver.njmax`. It logs one
  warning if either exceeds a quarter of its budget in explicit mode, or
  half otherwise. It runs even without contact-pair readback and does not
  repeat on reset.

Neither S0 nor the first step bounds later peaks or other sampled layouts.
Treat an “exceeded MJWarp limit” message as a failed run even if stepping
continues; increase the indicated capacity and retry.

## Newton: CPU MuJoCo queries and previews

On a compiled local `isaaclab-newton` rigid world, `world.mujoco_sidecar()`
returns a `MujocoSidecar` backed by the CPU model Newton compiled for MJWarp.
It does **not** translate the scene again or change the running simulation.
Check `world.capabilities.mujoco_sidecar` for backend support. This requires
Lab 3.0.0, Newton 1.6.1, MJWarp 3.12.0 and Warp 1.17.0, one solver world
per row, no sleeping and `update_data_interval=1`. Other backends, hosted
physics and deformable scenes (including VBD, proxy cloth and flex) are not
supported. Reacquire the sidecar after rebuilding the world.

```python
import mujoco as mj

# Compiled world with the conformance two-link arm. No call to world.step()
# is required after a reset or a state write.
sidecar = world.mujoco_sidecar()
m, d = sidecar.sync(0)
elbow, = sidecar.joint_ids("arm", "elbow")
upper, = sidecar.geom_ids("arm", "upper", "upper_bar")
lower, = sidecar.geom_ids("arm", "lower", "lower_bar")

# Ask about a different elbow angle without writing to Newton.
d.qpos[m.jnt_qposadr[elbow]] += 0.1
mj.mj_fwdPosition(m, d)
gap = mj.mj_geomDistance(m, d, upper, lower, 1.0, None)
print(sidecar.identity(upper), sidecar.identity(lower), gap)
sidecar.sync(0)  # discard the hypothetical state
```

* `env(i)` returns row `i`'s mutable `(MjModel, MjData)` **without**
  refreshing it. Copies are lazy and independent. `sync(i)` refreshes that
  same pair and calls `mj_fwdPosition` (`forward="position"`), then returns
  the pair. Use `sync(i, forward="full")` to run `mj_forward` before
  `mj_contactForce`. Use `sync(i, forward=None)` to skip forward entirely;
  derived poses and contacts are then stale. Pose queries use Newton world
  coordinates, including clone placement. Do not race sync with stepping or
  another sync: the host transfer buffers are shared by the sidecar.
* `identity(geom_id)` returns `(entity, link, geom)` in canonical scene names,
  not Newton's generated names. `geom_ids(entity, link, geom)` returns all
  matching IDs, including decomposition pieces. `body_identity`/`body_ids`
  use `(entity, link)` and `joint_identity`/`joint_ids` use `(entity, joint)`.
  Reverse lookups return tuples (empty if absent); body/joint IDs without a
  matching IR element, e.g. the world body, map to `None`.
* `copied_model_fields` lists the populated MJWarp model, option and statistic
  arrays refreshed on each sync. This includes broadcast rows and per-row
  overrides, e.g. friction, inertia, armature and gains. `opt.impratio_invsqrt`
  is converted to MuJoCo's `opt.impratio`. The copies disable compiled
  `sameframe` shortcuts: a per-row inertia frame may no longer coincide with
  a geom's frame. Every sync also refits the body collision trees in those
  inertia frames, even with `forward=None`. The solver overrides below are
  reapplied at sync. Edits to **other** model fields stay local and persist;
  undo them yourself. Never change model sizes, topology or array layouts.
* Sync copies solver positions, velocities, mocap poses, equality flags,
  activation and control state, applied forces, time, history, user data and acceleration
  warm start. Before the first step after reset or a state write, it converts
  that row's current Newton joint state and root anchors instead of reading
  stale MJWarp coordinates. Ordinary reset/write rows start with zero warm
  start. Control and applied forces reflect the last solver inputs, **not**
  pending Lab commands. Model changes queued in Lab are visible once the
  solver receives them.

**CPU solver overrides:** Newton can lock a free joint with `1e10` armature.
CPU MuJoCo 3.12 normalizes the convergence tests for an island by the sum
of its mass-matrix diagonal. A locked table can therefore make the test
pass at **zero iterations** on impact, leaving a light object in free fall
or launching it on the next step ([`engine_solver.c` lines 2380–2420](https://github.com/google-deepmind/mujoco/blob/3.12.0/src/engine/engine_solver.c#L2380-L2420)).
For the supported non-sleeping worlds, MJWarp solves the whole world and,
with positive iterations, starts an iteration before testing convergence
(`mujoco_warp/_src/solver.py` lines 3689–3735 in 3.12). The sidecar sets
`mjDSBL_ISLAND`. Even the live global `stat.meaninertia` can include a
massive kinematic floor's physical inertia. On rows with both kinematic
and dynamic DOFs the sidecar substitutes the mean of the template's
`dof_M0` over dynamic DOFs only. This scales convergence, not the masses,
armatures or inertia tensors. The statistic is fixed at build, even if
per-row mass edits are made later. Newton's own solver is unchanged.

**Contact timing:** `sync(i)` describes the current state, i.e. *after*
integration if just stepped. A contact readback after `world.step()` describes
contacts at the **start of its last solver substep**, like `d.contact` after
CPU `mj_step`. For one substep, sync first, step Newton once, then compare
that snapshot with the CPU contacts without syncing again. For multiple
substeps the last substep's input is generally not the initial state.

**Active contacts:** raw `d.contact` can include predictions at positive
separation. In MuJoCo 3.12, detection extends to `margin + gap`, but the
force threshold is `margin`. For example, a pair separated by 9.13 mm
may appear with `efc_address == -1` and no force. After position or full
forward, use `[c for c in d.contact if c.efc_address >= 0]` for contacts
included in the solve, as in `world.contact_pairs()`.

**Which contacts to trust:** the sidecar runs CPU MuJoCo's narrow phase.
Use `world.contact_pairs()` with `ContactPairsSpec` for what Newton actually
solved. Even at matching poses, mesh hull contact distances can disagree by
several tenths of a millimetre on individual frames. For example, on a settled
tabletop hull, CPU `mj_geomDistance` and the lowest transformed vertex both
gave −0.261 mm. MJWarp 3.12 reported +0.014 mm and excluded the contact
from the solve. The sidecar does not change either solver's contacts.

### Preview limitations

`sidecar.differences` lists records with `what`, `why`, `effect` and
`affects_preview`. Inspect them before using `mj_step`; the sidecar warns
once if a limitation affects previews.

| `what` | Effect |
| --- | --- |
| `explicit_actuator`, `lab_actuator` | Adapter efforts and Lab actuator models, including actuator nets, are not reevaluated. |
| `scheduled_targets`, `speed_clamp`, `parked_slots` | No command scheduling/latency, DeviceClamp callback or re-pinning of inactive choices. |
| `newton_contacts` | CPU queries use MuJoCo collisions, not Newton-injected contacts. |
| `islands` | CPU constraint islands are disabled to match MJWarp's whole-world solve. |
| `meaninertia` | Kinematic DOFs are omitted from the CPU convergence scale; the record gives the CPU and live values at build. |
| `inactive_contacts` | Positive gap can add inactive predictions to `d.contact`. Filter by `efc_address >= 0`. |
| `mesh_size` | For meshes, Newton's `geom_size` is the scale (often `(1, 1, 1)`), not the extents in a standalone CPU compile. Use `geom_aabb` or mesh vertices for bounds. |
| `mesh_narrow_phase` | CPU and MJWarp may disagree on mesh contact inclusion and response, even at the same pose. |
| `model_field` | A field with no compatible CPU layout retains the template value. |
| `unresolved_identity` | Collision name unresolved; the fallback includes the original shape label. |
| `visual_geoms` | Rays only see physics geometry. No visual occlusion mode: the solver retains no editable `MjSpec`, and physics-only clones do not load visual-only shapes. |

Even without a preview limitation, CPU double precision and GPU single
precision can diverge. The regression target is a maximum absolute joint
position error below `1e-3` rad or m over 50 steps at 2.02 ms with fixed
controls on a two-link arm and a bimanual finger close. This is not a
long-horizon or arbitrary contact-rich trajectory guarantee.

## Massless fixed links in PhysX

A rigid body can represent a massless frame in the canonical model, such as
Dex3's `g_palm` TCP or an empty hand wrapper. If that body owns no collider
and has no authored `MassAPI`, the shared Isaac stage builder gives it
0.001 kg of mass and
1e-6 kg·m² of diagonal inertia, the same floor used by the floating-6DoF rails.
This prevents Kit and OvPhysX from assigning their 1 kg and 0.004 kg·m² defaults.
The same rule runs on Newton. It applies on the working stage, before cloning,
after welding, for generated and referenced USD alike. Bodies with colliders
retain native inertia computation, including collider mass and density.

The loaded audit checks native mass and the largest absolute principal moment
against the floor only for the frames selected by this rule. It reports unavailable readback as a coverage gap, not a
pass. This check does not verify cooked PhysX collision geometry or filters.

<!-- generated sharp bits -->

## Fisheye cameras

Use `CameraSpec(..., distortion=Distortion("equidistant", (k1, k2, k3, k4)))` with explicit `Intrinsics`. All five variants render RGB, optical depth, range and labels natively. The adapter shifts both principal-point coordinates by +0.5 for native pixel sampling and authors all coefficients, including zeros. See [camera conventions](../concepts/worlds-and-renderers.md#camera-conventions) and [calibration import](../guides/hosted-assets.md#fisheye-cameras-and-calibration-import).

| Variant | Equidistant coverage | Native rule |
| --- | --- | --- |
| `isaaclab-newton.warp`, `isaaclab-newton.optix` | Full | OpenCV fisheye |
| `isaaclab-newton.ovrtx`, `ovphysx.ovrtx` | Full for square-pixel ideal lenses and accepted KB4 fits; partial otherwise | FTheta when eligible; OpenCV fallback requires θ < 90° |
| `isaaclab.rtx` (Kit) | Full for square-pixel ideal lenses and accepted KB4 fits; partial otherwise | FTheta when eligible; OpenCV fallback requires `θ_d <= width / (2 * fx)` and θ ≤ 100° |

On the RTX routes, square pixels (`abs(fx - fy) <= 1e-9 * fx`) allow the public USD FTheta model. The ideal inverse is exact: `θ = radius_px / fx`. For nonzero KB4 coefficients, the adapter fits the inverse quartic over the radius interval covered by valid pixels and accepts it only if the maximum radial error is ≤ 0.3 px. An excessive error triggers a warning and selects OpenCV fisheye, as do unequal focal scales. With `fx = fy = 400` at 1280×720, the ideal lens reaches 105.08° at a corner. For `k1=0.05, k2=-0.01` the fit error is 0.1182 px. With `fx=502.3`, `fy=332.7`, the ideal lens reaches 95.68° but Kit OpenCV stops at 73.00°.

The pipeline intersects native limits with the authored mask and warns with the lost pixel count and fraction. Check `world.build_report()["lens_limits"][camera_name][renderer]` or the output's metadata: `backend_lens_path`, `backend_lens_fit_error_px` for fitted or rejected lenses, and `backend_lens_rule` and `backend_max_angle_deg` for partial coverage. Use that output's `valid` mask, since routes may differ.

Kit and OVRTX measure ray distance starting at the near point. The adapter adds the near distance to report range from the optical centre. Raw FTheta Z is absolute even for rear hits: the portable `depth` is NaN for those hits. For fitted rays forward Z uses corrected range times the authored KB4 ray's Z component. Use `range` for the full valid image. Kit disables DLAA for fisheye-only RGB to avoid shifting subpixel edges. Mixed rigs keep the shared pinhole antialiasing setting.

## Choose a Newton renderer

```python
world = make_world(scene, physics="isaaclab-newton")  # OVRTX
world = make_world(scene, physics="isaaclab-newton", renderer="warp")
world = make_world(scene, physics="isaaclab-newton", renderer="optix")  # separate Lab 3.1 environment
```

A camera output can also name `isaaclab-newton.ovrtx`, `isaaclab-newton.warp`
or `isaaclab-newton.optix` explicitly. OVRTX draws in an RTX process without Kit; host Kit and Newton
separately when pairing them. Missing wheels and unavailable hardware are typed
errors; there is no silent fallback. Physics-only scenes do not load OVRTX.

Install `unienv-sim-isaaclab[newton]` with the NVIDIA package index
(`--extra-index-url https://pypi.nvidia.com`). Isaac Lab 3.0.0 pins
`ovrtx==0.5.1.385782` and `ovstage==0.2.1.385922`. Both wheels are governed by
the [NVIDIA Software License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/)
and the [Product Specific Terms for Omniverse](https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-omniverse/).
`ovphysx` is not required for Newton rendering. See the [OVRTX 0.5.1 driver requirements](https://nvidia-omniverse.github.io/ovrtx/0.5.1/driver_requirements.html).
For installations that cannot use those wheels, `[newton-warp]` and
`renderer="warp"` do not require them.

OVRTX is synchronous by default. Set
`SceneSpec(render=RenderSpec(backends={"isaaclab-newton": {"ovrtx": {"async_rendering": True}}}), ...)`
to pipeline capture. Once primed, frames lag by one capture (not one physics
step); the first capture and the first after reset are fresh. A masked reset
retires and primes the whole tiled camera product, not just the reset rows. The supported
Lab configuration uses the legacy detached OVRTX scene, not the experimental
OVStage override. In synchronous mode, an explicit camera pose or light edit
invalidates native temporal history. Cameras requested in the same pass are
prepared and captured together. A first capture after a rebuild starts with
fresh history, including when a light snapshot is restored before any capture.

**Lighting:** with OVRTX 0.7, batched cameras support per-environment distant,
point, spot, rectangle and disk lights. The adapter places one light per clone
at its world offset and sets both the camera's `omni:scenePartition` token and
[the light primvar](https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/scene_partitions.html#lighting).
The primvar alone does not isolate illumination. All clones share one dome.
Tiled RGB is not bit-identical to separate captures. A close-up mixed-colour
rectangle/disk test showed up to 2/255 in a nominally dark colour channel;
the wide-room test showed zero on unlit tiles.
With OVRTX 0.5.1 or an unknown SDK version, a batch still requires uniform
distant lights. Use one environment for local emitters on that version,
or select Warp for per-environment *distant* lights. OVRTX uses the native dome as
its sky when no separate background is requested. A fixed solid background uses
Lab's camera setting and leaves the dome light intact. Independent texture and
gradient backgrounds are reduced to a colour; per-row colours are not supported.

Kit RTX and OVRTX use the portable latitude–longitude convention: +X at the
central meridian, +Z at the north pole, and positive rotation about +Z. The
native dome reflects longitude relative to that convention, so at build the
adapter reindexes the texels into a separate losslessly compressed EXR. RGB's
build ledger records this as **baked**; the dome's sky, lighting, and rotation
still run natively. The source HDRI is not modified, even when another renderer
uses it in the same scene. The Kit and OVRTX installation extras include
`unienv-sim[hdr]` for the conversion. This change does not alter cubemap handling.

#### OVRTX ray offset

UniEnv sets `omni:rtx:geometry:rayOffset` to **30 µm** on every OVRTX
render product and checks the value at setup. With the automatic offset (`0`),
OVRTX 0.7.0 can darken surfaces near the first camera in a tiled submission.
Large partition bounds trigger this even if the objects expanding the bounds
are outside the view. Two identical views of white boxes under a dome gave
mean RGB 166 and 188 out of 255 after adding four 0.1 mm cubes at the corners
of an 18 m square in each partition. Both views gave 188 with the explicit
offset. OVRTX 0.5.1 did not show that discrepancy.

Single-view RGB can change slightly too. The offset is larger than the
float32 spacing at 100 m but small enough to preserve contact shadows on
sub-millimetre details. It does not change camera clipping, depth or IDs.
Revisit this workaround when the automatic setting passes the large-partition
shading regression on all supported SDKs, including at large world offsets.

#### OVRTX 0.5.1 partition bounds

OVRTX 0.5.1 can clip an animated mesh against stale scene-partition bounds
when only its vertices move. Parts of a cloth then disappear from RGB, depth
and segmentation, even on a front-facing surface. For batched split cloth
on OVRTX 0.5.x, UniEnv moves the origin of both faces to the cloth's current
XYZ minimum on each update. This keeps the local minimum at zero without
changing the world-space surface or the partition. The transform update can
slightly increase RGB noise when seeking back to an earlier frame.

Single-scene replay and rigid meshes are unchanged. OVRTX 0.7 tracks updated
[partition bounds](https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/scene_partitions.html#supported-object-types)
and does not need this workaround.

### Experimental: `isaaclab-newton.optix`

Use a separate Python 3.12 environment, an RTX GPU and an OptiX-capable driver
(tested on Linux with 595.99). Lab 3.0.0 does not ship `NewtonOptixRendererCfg`.
Do not combine `[optix]` with `[newton]`, `[newton-warp]`, `[ovphysx]` or `[kit]`.
From the unienv-sim checkout root, build the aggregate Lab wheel from the
`release/3.1.0` branch (tested at `2a1c47fc2b8c2e34247431cdf4b1fa9924fc577e`):

```bash
micromamba create -y -n unienv-sim-newton-optix -c conda-forge python=3.12 pip
micromamba activate unienv-sim-newton-optix
lab=$(mktemp -d)
git clone --filter=blob:none --depth 1 --sparse --branch release/3.1.0 \
  https://github.com/isaac-sim/IsaacLab.git "$lab/IsaacLab"
git -C "$lab/IsaacLab" sparse-checkout set source tools apps examples scripts
python -m pip wheel --no-deps "$lab/IsaacLab/tools/wheel_builder" -w "$lab"
python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
python -m pip install "$lab/isaaclab-3.1.0-py3-none-any.whl" -e packages/unienv-sim \
  -e 'packages/unienv-sim-isaaclab[optix]'
python -m pip check
```

The stack uses Newton 1.9.0, MuJoCo Warp 4.1.0, Warp 1.20.0 and warp-optix
0.3.2. Neither Kit nor OVRTX is needed. Select the route explicitly; the
Newton default is still OVRTX. An unavailable OptiX runtime or an unexpected
Warp backend raises `UnsupportedError`. For the optional nightly MuJoCo split
pairing, pass `--python isaaclab-newton.optix=/absolute/path/to/optix/python`
or quote `"isaaclab-newton.optix"` as a `[python]` key. This does not replace
the normal `isaaclab-newton` interpreter.

The [Newton OptiX renderer](https://isaac-sim.github.io/IsaacLab/main/source/concepts/renderers.html)
runs camera queries eagerly. It supports rigid geometry only: no particles,
deformables or Gaussian splats. It shares Warp's calibrated, unshadowed RGB,
metric depth and label palette. Geometric normals are derived from depth.
Large clone offsets and rays exactly on silhouettes can change edge hits
between the two implementations. In a 256-environment box scene, maximum
depth disagreement on shared hits fell from 1.52 mm to 0.52 mm or less with
`options={"env_spacing": 1.0}`; only reduce spacing if the scene fits.
The 3.1 setup is for renderer evaluation. Native option schemas still target
3.0 and issue a version warning; use the pinned 3.0 stack for full native
checkpoint and speed-clamp support.

## Kit-less PhysX

```python
world = make_world(scene, physics="ovphysx")  # OvPhysX + OVRTX
```

Install `unienv-sim-isaaclab[ovphysx]` in a separate Python 3.12 environment
with `--extra-index-url https://pypi.nvidia.com` and a supported RTX driver.
The extra uses Isaac Lab 3.0.0's `ovphysx` and `ovrtx` extras and their pinned
wheels (`ovphysx==0.6.4.72118723`, `ovrtx==0.5.1.385782`,
`ovstage==0.2.1.385922`). These packages carry the NVIDIA Software License
Agreement and Product Specific Terms for Omniverse linked above. Do not load
this route in a Kit process. No renderer silently takes OVRTX's place.

OvPhysX uses `physics.backends.ovphysx.ovphysx` for `OvPhysxCfg` settings. It
is not a drop-in replacement for `PhysxCfg`; in 3.0.0 the options are different,
and `solver_type` is not a field of `OvPhysxCfg`. The adapter builds a native
USD scene, including portable collisions and drives. Rigid assets use native
clone replication; deformables load all authored clone meshes. OVRTX's
intrinsics, RGB, metric depth and label formats are the same as on Newton.
The normal pass derives camera-space geometric normals from depth. RGB need
not match Kit: the two renderers use different lighting/exposure pipelines.

The [Lab 3.0.0 OvPhysX concept](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/physics-backends/ovphysx.html),
[renderer concept](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/renderers.html)
and [release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.0.0)
cover the Kit-less runtime, OVRTX, cloning, sensor and deformable paths. The
installed `isaaclab_ov.physics.OvPhysxManager` publishes rigid poses and
cloth/volume points through its scene-data provider. Its 3.0.0 build lacks
`setup_deformable_body` for spawning Lab deformable property fragments, so the
adapter uses the equivalent public `ovphysx.utils.deformable` USD utility for
an already triangulated or tetrahedralized mesh and verifies the native rest
mesh before exporting state. It does not depend on private simulator fields.

A two-row conformance comparison at a 5 ms timestep transferred the initial
Kit L0 packet to OvPhysX. The box drop's root poses/twists and net contact
forces matched exactly in the 120-step sample, with a settled vertical force
of 19.62 N per row. In a 200-step articulated-arm probe with opposing, varying
position commands, maximum joint differences were 2.98e-8 rad and 1.43e-6 rad/s.
This tests those scenes and settings; it does not establish solver equivalence.

In the matching volume self-contact probe (2 mm radius, 0.25 m/s approach),
4 and 8 mm start gaps produced the same interpenetration with contact on
and off. At 10 mm contact reduced but did not prevent penetration; at 12
and 16 mm the minimum face-to-face gap was +2.44 mm. Six radii was the
smallest tested start gap that stayed clear, not a universal threshold.


**OvPhysX sharp bits.** The portable `BodyProperties` mass path remains available.
Friction and restitution can be authored in USD or sampled during scene setup and
reset. Explicit per-row runtime material reads/writes are disabled by default.
`options={"runtime_materials_on_cpu": True}` opts into synchronous transfers of
shape buffers, indices, values, and results; do not use it in a control loop.
The build report records the opt-in. For recordable native range sensors, an
explicit rigid USD mesh target follows its body's transforms, including indexed
moves; world-static meshes are cached. This does not claim the portable Range
contract for arbitrary live collision geometry. Fixed deformable attachment
mounts on OvPhysX keep their authored bind pose, including across reset.


### OVRTX RGB on RTX 3080

On the dual-GPU test host, the initial run returned black RGB on an RTX 3080
with driver **595.99.02** and OVRTX **0.5.1.385782**; depth and link labels
were correct. The same 3080, driver, and wheel produced color when the process
could access only the 3080. This is not an Ampere RGB limitation. The verified
workaround is single-device visibility and consistent device selection; the
original failing condition has not been isolated to one driver or SDK setting.

Both `ovphysx.ovrtx` and `isaaclab-newton.ovrtx` refuse RGB with a typed
`UnsupportedError` on the measured Linux configuration: driver 595.99.02,
RTX 3080 selected and an RTX PRO 6000 Blackwell Max-Q still visible to NVML
(`nvidia-smi`). The guard is independent of the SDK version: the failure was
also observed on OVRTX 0.7.0.1794596436. It does not refuse geometry-only
outputs. A standalone OVRTX SDK probe with no physics or Lab also returned
black LDR and near-zero HDR from `RealTimePathTracing`, with correct depth
and albedo. The same scene rendered correctly on Blackwell, and in standalone
`PathTracing` on the 3080.
The adapter does not silently switch render modes.

Reproduce with `unienv_sim.conformance.scenes.grey_card(path)` at the origin,
a camera at `(0, 0, 2)` with wxyz `(0, 1, 0, 0)`, and `Intrinsics(160, 160, 80, 80)`.
Keep the default dome. Use a downward distant light at 1,800 lux and a solid RGB background
`(0.05, 0.1, 0.2)` at 614.4 nits. With `ovphysx.ovrtx`, the isolated 3080 gave
RGB max 192 in both the RGB-only camera request and the RGB, depth, and
`seg_link` request. The latter returned 1,296 card pixels at 1.99 m. Both
requests authored `RealTimePathTracing`, not Minimal mode. The default color
route can still request depth internally for its camera processing, even when
the caller asks for RGB only. A 640×480 RGB-only `isaaclab-newton.ovrtx` card
preview also matched the published Blackwell frame at the same camera and
asset digest (mean absolute RGB difference 0.98 on the 0–255 scale).

Use a single-GPU host or isolate the selected GPU by physical UUID, for
example with NVIDIA CDI. On a multi-GPU host, `CUDA_VISIBLE_DEVICES` alone
does not constrain Vulkan device visibility. Set OVRTX's `active_cuda_gpus`
and the USD render product's `deviceIds` to the same visible CUDA ordinal
(`"0"` and `[0]` when only one GPU is visible). Verify OVRTX's CUDA-to-Vulkan
mapping and active physical GPU before relying on RGB. An unrestricted host
with only the environment variable is not a verified substitute.

**Without a container on Linux x86-64**, launch a fresh renderer process
from the checkout. First identify the card by name; the example assumes
`nvidia-smi` index 1 is the 3080. The first wrapped command should list
only that card. Replace the second command with your renderer invocation.

```sh
nvidia-smi --query-gpu=index,name,uuid --format=csv,noheader
uuid=$(nvidia-smi -i 1 --query-gpu=uuid --format=csv,noheader)
python3 scripts/ovrtx_gpu.py "$uuid" nvidia-smi -L
python3 scripts/ovrtx_gpu.py "$uuid" python render.py
```

The launcher uses the physical UUID to find `/dev/nvidiaN`, sets
`CUDA_VISIBLE_DEVICES` to the UUID, and uses Linux Landlock to deny opens of
other numbered NVIDIA devices in the command and its descendants. No root,
Docker or user namespaces are needed. Use `cuda:0` inside the process.
On the test host NVML and CUDA then saw only the 3080, and Vulkan listed the
3080 and a software renderer. The 160×160 card returned RGB max 192 with
OvPhysX on OVRTX 0.5.1 and 191 with Newton on 0.7.0. Under the same launcher
on both GPUs, 640×360 Newton 0.7.0 frames differed by a mean absolute 0.02
RGB levels on the card and 0.77 on a procedural sponge on an oak table
(0–255 scale).

This is a headless device-selection aid, **not a security boundary**.
It needs `/proc/driver/nvidia/gpus` and Landlock ABI ≥1; use ABI ≥2 for
cross-directory renames such as USD export cache writes. It does not hide
`/proc/driver/nvidia` entries, filter DRM nodes or revoke already open file
descriptors. Landlock grants file access under existing top-level directories
and `/dev` entries, not new siblings. The process cannot gain privileges via
exec. Run the wrapper on the renderer host, not just the client.

## Deformables

All three backends import the cached canonical cloth triangles and volume tetrahedra, and
transfer `(N, V, 3)` position and velocity in portable world coordinates. Isaac Lab's
clones use translated native origins; these do not enter state. Kit and OvPhysX verify native
simulation, collision and rest data against the authored mesh. Unexpected topology is
refused, not silently re-tetrahedralized or compacted. This says nothing about matching
dynamics across solvers.

| Backend | Representation | State | Attachments | Self-collision | Two-way rigid contact | Rendering |
| --- | --- | --- | --- | --- | --- | --- |
| PhysX | Volume | Exact | Native, fixed bind pose | Approximated, gap-limited | Native | Exact, RTX state mirror |
| PhysX | Cloth | Exact | Native, fixed bind pose | Native, rest-neighbour filter | Native | Exact, RTX state mirror |
| PhysX | Rod | Refused | Refused | Refused | Refused | Refused |
| OvPhysX | Volume | Exact | Native, fixed bind pose | Approximated, gap-limited | Native | Approximated fused OVRTX RGB/depth/IDs and depth-derived normals (visibility) |
| OvPhysX | Cloth | Exact | Native, fixed bind pose | Native, rest-neighbour filter | Native | Approximated fused OVRTX RGB/depth/IDs and depth-derived normals (visibility) |
| OvPhysX | Rod | Refused | Refused | Refused | Refused | Refused |
| Newton | Volume | Exact | Mapped fixed targets; approximated driven pins | Native, shared scene settings | Approximated, lagged proxy | Approximated OVRTX RGB/depth/IDs and depth-derived normals (visibility). Warp RGB/depth/normals, IDs refused |
| Newton | Cloth | Exact | Mapped fixed targets; approximated driven pins | Native, shared scene settings | Approximated, lagged proxy | Approximated OVRTX RGB/depth/IDs and depth-derived normals (visibility). Warp RGB/depth/normals, IDs refused |
| Newton | Rod | Approximated | Native position pins on fixed mounts | Native nonadjacent contact; disabling it alone is approximated | Approximated, lagged proxy | Mapped RGB/depth/normals/IDs |

- **PhysX:** explicit vertex IDs bind to an exposed rigid/robot link at its authored offset.
  Driven links follow the constraint; a fixed single-body mount stays at its bind pose.
  A root-pose write that moves that fixed mount is refused. The GPU rigid-body tensor
  view cannot set a kinematic target, and a tensor teleport alone did not move the pin.
  Mount, initial joints and deformable pose must determine one fixed bind configuration.
  Self-collision uses the native PhysX rest-neighbour filter. The rest offset is the
  requested radius (2 mm by default with self-collision enabled); the filter and
  contact offsets are twice the radius.
  **Volume self-contact is gap-limited.** For two 40 mm cubes at 2 mm radius,
  starting 6 mm apart gave no response at 0.25 m/s, 10 mm gave partial contact,
  and 16 mm (8 radii) passed a strict vertex-separation test at 0.25 and 0.5 m/s.
  Contact onset was around five radii; this is a measured fixture limit, not a
  general exclusion formula. Lowering the public rest/contact offsets and
  self-collision filter distance did not recover the 6 mm case. Cloth is native.
  Native PhysX replication does not copy these deformables;
  the adapter uses USD clones plus one inverted collision group per environment, as the
  authored PhysX Lift tasks do. Portable intra-asset exclusions remain per-shape pairs.
  The adapter sizes the broadphase buffer quadratically in total deformables,
  adds local-pair headroom, rounds up to a power of two, and retains the native
  default as a floor. At 1,024 clones with 1–4 cloths each, low-buffer PhysX
  diagnostics reported 0.53, 2.16, 4.91 and at least 8.78 million pairs; the
  fourth also hit the upstream surface limit. A 1,024×3 scene gets 8,388,608
  entries automatically; 2,048×1 gets 4,194,304. The automatic ceiling is
  67,108,864 entries (about 2 GiB at the measured 32 bytes per entry). An
  explicit `physics.backends.isaaclab.physx.gpu_found_lost_pairs_capacity`
  wins if it meets the estimated minimum; smaller values are refused rather
  than risking silent contact loss. If the estimate exceeds the automatic
  ceiling, reduce the batch or supply a sufficient buffer explicitly after
  checking GPU memory. The buffer won't raise the surface limit: the adapter
  refuses 4,096 or more cloth instances in this Isaac Sim release.
  The soft open-file estimate is 384 + 3 per deformable instance, fitted to
  observed peaks of approximately 320 + 2 per instance. The build raises and
  logs the process soft `RLIMIT_NOFILE` as needed, without changing the hard
  limit. Increase the shell or service's hard limit only if the typed build
  error requests it. Find the effective values and estimates under
  `native_options.physics.effective` in the BuildReport.
- **Materials:** PhysX volume uses Young's modulus and Poisson's ratio directly. PhysX
  cloth maps isotropic integrated membrane stiffness through thickness; independent
  stretch/shear combinations that cannot be represented are refused. Newton volume
  maps E/ν to Lamé moduli; Newton cloth maps areal density and substitutes triangle
  elastic/area terms and an edge bending term. The latter is an approximation, not an
  equivalent constitutive law. A Newton scene must share rigid-contact friction and,
  if nodal self-contact is enabled, the self-contact flag and radius.
  For cloth with explicit `contact_thickness`, Newton uses half the value for
  rigid-contact particle radius but **all** of it for VBD self-contact distance.
  Isaac Lab 3.0 exposes that distance as `particle_self_contact_radius`; its
  detection query margin is twice that distance. A legacy `radius` instead
  supplies both radii unchanged. Do not mix the modes in a self-contact scene.
  PhysX uses half the explicit thickness for its collision rest offset.
- **Newton coupling:** Isaac Lab 3.0 ships experimental-public `CouplerProxyCfg` in
  `isaaclab_contrib.coupling`. In a mixed scene, MJWarp owns rigid bodies and retains
  its normal solver options; VBD owns cloth and volume particles or the cable
  segments. There is no implicit switch of rigid objects to VBD. The proxy moves
  from MJWarp to VBD; `two_way` gives lagged, under-relaxed force feedback (0.15),
  not a simultaneous or symmetric solve. `one_way` sets feedback to zero. A scene
  with proxies has one shared mode, and coupled contact sensors are refused.
  The VBD entry follows the authored Franka tasks with 10 iterations and two
  substeps for cloth/volume or four for cable. Shared contact friction does not
  provide a separate friction pair for each deformable. Fast/high-impulse contact
  can be unstable with explicit feedback. The small-gripper probe needed a 1 ms
  tick; larger ticks rebounded rather than sustaining a squeeze. At 1 ms the late
  mean block width was 136.4 mm versus 140.0 mm unloaded, and mean summed finger
  travel was 40.6 mm versus 81.6 mm unloaded. With one-way coupling, both loaded
  and unloaded travel were 81.6 mm.
- **Newton cable:** `CableObjectCfg` requires one standalone, open unwelded curve.
  Reads average adjacent segment endpoints at unpinned interior vertices and use
  the incoming segment endpoint at a pinned interior vertex, as the Newton
  importer does. Writes reconstruct fixed-length segment poses and
  linear/angular velocities. Axial state and twist are not conserved; the rest centerline and vertex IDs
  are unchanged. Young's modulus and its isotropic shear modulus map to the
  elastic settings. Lab's 3.0.0 `CableMaterialCfg` has no damping fields; the
  Newton USD schema 0.8.0 exposes them, and the adapter applies the requested
  damping to stretch, shear, bend and twist. Static point pins use Newton's
  documented `PhysicsAttachment` import. Two native vertex constraints give a
  cantilever without a post-step projection; this is not an orientation weld.
  In the two-clone, 120-tick probe, the one-point, two-point and middle pins
  drifted at most 2.87, 0.72 and 2.39 µm respectively. Newton warns that parallel
  ball joints on one segment can behave differently in other configurations.
  With damping 5 instead of zero, the test tip reached a minimum and final
  height of 0.825 m instead of 0.499 m and 0.839 m.
  Articulated and moving cable mounts remain refused because the importer has
  no verified reaction path through the MJWarp/VBD proxy. Cable self-contact cannot be selected
  independently of capsule collision: the BuildReport records that nonadjacent
  capsules may contact even when portable self-collision was not requested.
  Explicit cable friction also sets the scene's default shape friction, so may
  affect rigid shapes without an authored material. Installed PhysX has
  no `CableObject` implementation, and the upstream cable lift is Newton-only.
- **Newton nodal pins:** cloth and volume use Lab's `write_nodal_kinematic_target_to_sim_index`
  and `write_data_to_sim`. A stationary target is mapped, not exact: under load,
  the fixed-pin probe drifted up to 1.3 mm vertically, and after a larger drive
  the pin wandered up to 2.3 mm even after the mount stopped.
  Moving targets follow the link pose read at the start of each outer tick, without
  a pin reaction force. Both cloth and volume pins followed a 35 mm driven
  articulation slide within 0.07 mm. An abrupt 40 mm masked root teleport
  reached the translated target within 10 mm; this is not an exact moving weld.
  These targets do not replace a two-way attachment solver.
- **Rendering:** RTX draws the portable boundary directly from state and supports
  labels. Fused OVRTX draws live Newton USD geometry with RGB, metric depth and
  labels for cloth, volume and rods; normals are approximated from depth.
  The USD Preview Surface retains the authored cloth and volume colour.
  Fused Warp draws RGB, metric depth and normals for cloth, volume and rods;
  Warp drops cloth and volume colour and all deformable opacity. With culling
  off, Warp sees both sides of a sheet but keeps the winding normal on back
  hits. With a single overhead light and no dome, a flipped patch stayed at
  0.40 m depth but went from grey (181) to black (0). The fused Warp camera
  uses Newton's solver triangles, not an independently authored USD skin.
  Duplicating those triangles would change physics. Use OVRTX for two-sided
  cloth lighting: its USD surface has `doubleSided` enabled and the same
  flip changed the median colour by only one RGB level. Native rod
  capsules carry RGB colour and segmentation through their authored label prims.
  Cloth and volume hits have a
  single synthetic triangle ID, so they cannot expose per-object segmentation.
  Split Newton Warp rendering does not support deformables. Split OVRTX supports
  [cloth only](#split-ovrtx-cloth).
  On Isaac Lab 3.0.0 with fused OVRTX 0.5.1, sharply curved cloth can lose triangles in
  RGB, depth and IDs even with USD `doubleSided` set. The same
  probe saw 20,915 OVRTX hits and 56,223 Warp hits. The closed volume sometimes
  returned a deeper face. This is independent of flat versus smooth shading;
  use Warp for two-sided cloth depth where labels are not required. The OVRTX
  build report marks cloth and volume visibility approximated for RGB, depth,
  IDs and derived normals.

  Kit RTX and fused OVRTX default to native smooth shading on cloth and volume. The render
  mesh uses the USD Catmull–Clark scheme with an explicit refinement level of
  zero: RTX interpolates shading normals, but does not subdivide the triangles.
  No adapter-computed normals are uploaded. To see the individual facets, set
  `render_options={"isaaclab": {"deformable_shading": "flat"}}` in `make_world`.
  For OVRTX, pass `render_options={"isaaclab-newton": {"deformable_shading": "flat"}}`.
  Both modes preserve the renderer's depth and labels, and `"smooth"` requests
  the default explicitly.
  Newton Warp accepts `"flat"` and refuses `"smooth"`: its soft-triangle ray path
  has no live vertex-normal input. Rod capsules retain their analytic normals.

### Split OVRTX cloth

`ovphysx.ovrtx` and `isaaclab-newton.ovrtx` can render canonical cloth packets
without stepping a solver, including [recorded MJWarp episodes](../guides/recording.md).
Each cloth has two single-sided meshes of opposite winding per environment,
sharing the entity colour or [ClothGrid visual material](../concepts/scene-description.md#deformables)
plus its segmentation ID. Each update uploads world-space
vertices and area-weighted vertex normals synchronously. The meshes are outside
Lab's cloned scene to keep different deformations from sharing a clipping bound.
A cloth-only mirror uses an empty `_unienv_clone_anchor` for Lab's camera clone
transforms. It has no geometry or label.

Every frame must supply `vertex_pos` in canonical order. This route refuses
`deformable_shading="flat"` (`output.isaac.deformable_ovrtx_flat`); leave it
unset or use `"smooth"`. Split volume and rod surfaces still raise
`output.deformables.unsupported`.

### Upstream checks at Isaac Lab 3.0.0

The [3.0.0 release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.0.0)
list VBD, rigid/deformable coupling, Warp cameras and cable examples. The versioned
[deformables and cables](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/deformables.html)
concept and [deformable object how-to](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/how-to/run_deformable_object.html)
cover the asset paths. The installed `isaaclab_physx.assets` has no cable asset,
matching the concept table. PhysX self-contact uses the installed
`PhysxDeformableBodyCfg.self_collision` and `self_collision_filter_distance` fields
on Isaac Sim 6.2.0.0. The [Omni Physics 110.1 deformable guide](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/110.1/dev_guide/deformables/deformable_bodies.html)
describes the offset controls, but neither it nor the Lab 3.0.0 how-to promises
close-rest volume self-contact. The fixed mount test separately showed the
installed public GPU rigid-body view cannot write kinematic targets.

The versioned [cable collision](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/deformables.html#cable-collision)
and [cable limitations](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/deformables.html#cable-limitations)
sections describe non-adjacent segment contact, position-only ball pins, and no Lab cable
material damping fields. `NewtonCurvesDeformableMaterialAPI` in Newton USD Schemas
0.8.0 and Newton 1.6.1 cable material import supply the damping mapping. The installed `CableCfg`/`CableObjectCfg` do not expose a switch
that separates cable self-contact from rigid contact; the portable adapter does not
advertise independent cable self-contact control. The installed `CableObject`
validates an unwelded articulation with exactly N−2 cable joints for N vertices.
Multiple pinned positions are not equivalent to a native end fitting. The
[VBD guide](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/how-to/solver_tuning_vbd.html#newton-vbd-proxy-coupling)
and [coupled solvers concept](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/coupled_solvers.html)
locate `isaaclab_contrib.coupling` and state the contact-sensor restriction, which
is also implemented by the installed coupling manager. The adapter does not use
experimental ADMM attachments or expose a general inter-solver attachment.

The versioned [renderers concept and examples](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/renderers.html)
and [camera output guide](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/sensors/camera.html)
list Warp segmentation in general, not per-deformable identity. The installed
Newton 1.6.1 ray tracer broadcasts one synthetic triangle hit ID for soft meshes;
the installed Lab Warp semantic mapper marks synthetic hits unlabelled. This
agrees with the RGB/depth hit and missing-ID probes. The installed cable geometry
provider and deformable simulation data use the physics clone plan; the adapter
has no independent Warp bridge for deformable vertices on a split route.

### Authored Isaac Lab tasks

The installed `isaaclab_tasks` registers `Isaac-Lift-{Soft,Cloth,Cable}-Franka`
and each `-Camera` variant. The separate MPM particle tasks in contrib are
`IsaacContrib-Franka-Pour` and `IsaacContrib-UR10-Particle-Push` (outside this
adapter's scope). The installed `isaaclab_tasks_experimental` contains no
registered deformable or particle task.

Run `scripts/smoke_isaac_deformables.py` with the Newton interpreter and Lab's
optional tetrahedralization dependencies to compare the three camera tasks
with portable rebuilds. The smoke comparison uses the same Franka USD, timestep,
material presets and number of ticks, and reports centroid displacement rather
than assuming matching meshes, resets, commands or pixels. In a three-action
run the centroid displacement differed by 27.53 mm (soft), 18.87 mm (cloth) and
5.91 mm (cable); all six runs stepped and produced nonconstant RGB.

### Calibration and reproducibility

The fitted overrides are reports, not default materials. Cloth uses the MuJoCo
reference; volume uses the Genesis FEM reference. Newton cloth now includes the pinned sag fixture. The Newton rod cantilever also uses MuJoCo.
The volume reports include two held-out platen loads and two held-out release
heights, with per-channel relative RMSE. The shared 10% application gate still
applies to every channel. No calibration changes the portable material values
or establishes solver equivalence.

| Backend | Cloth fit | Volume fit |
| --- | --- | --- |
| PhysX | [MuJoCo sag and drape](../design/data/isaac-deformables/isaaclab-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-volume.json) |
| Newton proxy | [MuJoCo sag and drape](../design/data/isaac-deformables/isaaclab-newton-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-newton-volume.json) |

Case relative RMSE before → after: PhysX sag **20.64 → 12.27%**, drape
**4.46 → 4.41%**, compression **8.46 → 6.14%**, bounce **37.11 → 27.87%**;
Newton sag **27.74 → 5.08%**, drape **4.97 → 5.37%**, compression
**47.58 → 10.02%**, bounce **7.03 → 9.38%**, and rod cantilever
**72.17 → 59.06%**. The Newton cloth and rod fits did not converge within the
budget. The cloth case channels are below 10%, but the fit trades a little drape
accuracy for sag. The rod remains above the application gate.
The worst held-out volume channel was **62.12%** on PhysX
and **32.32%** on Newton. Neither combined volume fit passes the application
gate, and the Newton fit trades some bounce accuracy for compression.

Run the CLI with the candidate's interpreter and, when the reference simulator
is installed separately, `--reference-python` pointing at that interpreter.
For example, with the two paths set by the caller:

```sh
"$NEWTON_PYTHON" scripts/calibrate_deformables.py isaaclab-newton cloth_sag cloth_drape \
  --device cuda:0 --reference-device cpu --reference-python "$MUJOCO_PYTHON" \
  --parameter tri_ke=32,2,2000 --parameter edge_ke=0,0,.2 \
  --evaluations 5 --report /tmp/isaaclab-newton-cloth.json
```

Other fit starts and bounds (`initial,low,high`, five optimizer evaluations except rod: eight):

| Fit | Native parameters |
| --- | --- |
| PhysX cloth | `youngs_modulus=20000,1500,100000`, `surface_bend_stiffness=0,0,500000` |
| PhysX volume | `youngs_modulus=20000,3000,80000`, `elasticity_damping=.003,0,.15` |
| Newton volume | `k_mu=8000,1200,32000`, `k_lambda=8000,1200,32000` |
| Newton rod | `stretch_stiffness=20000,1000,1000000`, `bend_stiffness=20000,100,1000000`; [MuJoCo cantilever report](../design/data/isaac-deformables/isaaclab-newton-rod.json) |

## Kit / PhysX parity

- **Clone collision isolation (mapped):** rigid-only batches use Isaac Sim
  6.2's `Cloner.replicate_physics(enable_env_ids=True)` without an inverted
  group per clone. Lab 3.0.0's per-asset replicator disables these IDs. In a
  fresh process that route worked, but 40 overlapping clones lost isolation
  after an RTX world and a contact world in the same process; the environment-ID
  route passed. Warm builds were about 0.6 s faster than parsing the same scene
  through USD; no tick-speed advantage was verified. The native replicator
  logs an unsupported prim type for `PhysicsCollisionGroup`. Portable and
  verbatim asset-local opt-out exclusions are compiled to `PhysicsFilteredPairsAPI`
  for rigid replication. Inverted, merged or external native group rules
  cannot use that translation; use one environment or portable IR exclusions.
  Deformable batches still parse USD with one inverted group per clone and
  refuse native groups because they require an independent group graph.
  See the [Isaac Sim Cloner API](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/py/source/extensions/isaacsim.core.cloner/docs/index.html)
  and the [Omni Physics 110.1 collision-group and filtered-pairs guide](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/110.1/dev_guide/rigid_bodies_articulations/collision.html#collision-group-filtering).
  The [OpenUSD group schema](https://openusd.org/release/api/class_usd_physics_collision_group.html)
  allows merging and inversion; the Lab 3.0.0 release notes do not promise
  replication of those group graphs. In the installed Isaac Sim 6.2.0.0, the
  `Cloner.replicate_physics()` path skips USD parsing and PhysX logs
  `Replication of this type is not supported: 589824` for native group prims.
  This is a replication limit, not a restriction on single-environment USD parsing.
- **Lighting:** Kit shares equal distant lights and partitions varying distant
  lights. Sphere, spot, rectangle and disk lights follow their clone's origin,
  so even equal local poses require partitions in a batched world. Partitioned
  analytic lights are **exact** without a light-sampled dome. With a dome and
  more than one environment, the adapter **refuses** those lights at build time,
  including when the dome's initial intensity is zero. Under the same condition,
  `set_light` raises `UnsupportedError` for partial masks and differing per-row
  values; full-batch uniform edits to shared distant lights still work.

  Keep the dome and use uniform distant lights, or use `Lighting(dome=None)`.
  To retain the sky and its reflections/refractions without diffuse dome
  lighting, use `render_options={"isaaclab": {"dome_light_upper_lower_strategy": 3}}`.
  This public Lab mode (Limited Image-Based Lighting) is opt-in;
  its diffuse dome loss is reported as **dropped**. Modes `0` (default) and `4`
  sample the dome as a light and cannot be combined with partitioned lights.

  The [Kit 110.1 notes](https://docs.omniverse.nvidia.com/dev-guide/latest/release-notes/110_1.html)
  announce partitioned analytic lights; [Lab #8698](https://github.com/isaac-sim/IsaacLab/issues/8698)
  describes limitations of partition selectors with a dome. The Lab 3.0.0
  [renderer docs](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/renderers.html)
  and [release notes](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/refs/release_notes.html)
  do not guarantee that combination, and the
  installed `IsaacRtxRenderer.prepare_stage()` sets camera and geometry
  selectors, not a remedy for the dome interaction. Lab 3.0.0's public
  `IsaacRtxRendererGlobalSettingsCfg.dome_light_upper_lower_strategy` maps to
  the [RTX dome setting](https://docs.omniverse.nvidia.com/materials-and-rendering/latest/rtx-renderer_common.html#dome-light).
  Below are independent grey-card measurements on Isaac Sim 6.2.0.0
  (Kit 110.4.0); the leaking cases were probed before the refusal.

  | Two-clone rig | Linear RGB means (env 0 / env 1) |
  | --- | --- |
  | Partitioned distant 1700/850 lux, no dome | 0.4015 / 0.1998 |
  | Same lights, sampled dome; authored at build | 0.6580 / 0.4541 |
  | Same lights and dome; values set at runtime | 0.8483 / 0.6489 |
  | Same lights and dome; strategy 3 | 0.4129 / 0.2058 |
  | Partitioned sphere and sampled dome | 0.1518 / 0.2392 (expected 0.1685 in each) |

  Equal distant lights share one emitter: with the sampled dome the measured
  means were 0.487 at one clone, 0.465 at two and 0.468–0.506 at four. In a
  256-environment rig without a dome, an all-row partitioned edit added about
  104 ms to the next capture, not to steady-state capture.
- **RGB denoising:** Kit uses native-resolution DLAA for scenes with RTX RGB.
  Each fresh RGB capture resets the previous frame's accumulation and renders
  two subframes at the requested state, without stepping physics. Cached frames
  and depth/segmentation-only requests do not incur the extra subframe. At
  256 × 64×64, the independent probe measured 49–55 ms per step and RGB
  capture, up from 27–29 ms. RTX skips DLAA for a tiled render target if either
  atlas dimension is below 64 pixels; the BuildReport marks denoising dropped
  on the affected camera. If RGB and depth-only cameras share an RTX renderer,
  internal RGB buffers are allocated on all cameras to prevent Lab 3.0.0's
  process-global setting from blacking out the RGB cameras. The public
  output list does not change. The cloth and grey-card teleport probes preserve metric depth and segmentation
  exactly; the small residual RGB differences are concentrated at object edges.
  The [Lab 3.0.0 renderer API](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/api/lab_physx/isaaclab_physx.renderers.html)
  exposes DLAA and the DLSS Performance/Balanced/Quality upscaling modes, not
  separate whole-renderer quality presets. We do not use DLSS upscaling: in
  Isaac Sim 6.2 it shifted depth or labels on a few thin cloth edge pixels.
  The [Replicator capture guide](https://docs.isaacsim.omniverse.nvidia.com/latest/replicator_tutorials/tutorial_replicator_sdg_workflows.html)
  describes history reset and static subframes. For the tiled camera lifecycle,
  the adapter uses `UsdContext.reset_renderer_accumulation()` and Lab's
  `ensure_isaac_rtx_render_update()` instead of scheduling a Replicator recording.
- **Materials:** `UsdPreviewSurface` opacity textures with `alpha_mode="mask"`
  are **mapped**. Tangent-space normal maps are **approximated**: the visual
  contrast has the expected sign, but the independent probe measured a
  51-degree shading normal for a texture encoding approximately 67 degrees.
  Geometric camera normals are independent and **approximated** from depth.
- **Fixed tendons (approximated):** limits use a soft penalty with default
  stiffness 500,000 in native force per unit of tendon length. Set
  `options={"fixed_tendon_limit_stiffness": value}` to change it. Static
  extension is approximately tendon load divided by stiffness, e.g. about
  20 μm under a 1 kg load with unit gearing. The joint-space stiffness for a
  single axis with coefficient `c` is `k*c²`. The effective gain is in the
  BuildReport. A standalone slack `rest_interval` uses the same penalty pair
  at the requested spring stiffness, with the scalar spring disabled. Kit
  refuses a simultaneous independent `range`: the
  [Isaac Lab 3.0.0 Articulation API](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/api/lab_physx/isaaclab_physx.assets.html)
  and installed `articulation.py` expose only one limit pair and the 3.0.0
  release notes do not add a second. Use Newton for the combined request.
- **Cooked collision audit:** the review found that Isaac Sim 6.2 RepX exports
  expose cooked hull points and per-shape filter words, but invalidate live
  tensor views. Disposable-stage readback belongs to the asset-import work;
  an eligible-pair table is not available through the audited API.

## Newton / Warp parity

- **Scalar joint stops:** for revolute and prismatic joints with two finite
  limits, Newton uses the MJCF defaults `solreflimit=(0.02, 1)` and
  `solimplimit=(0.9, 0.95, 0.001, 0.5, 2)`, or the source MJCF settings
  (including inherited joint classes). Authored USD `mjc:` fields take
  precedence; explicit Newton limit stiffness or damping is left alone.
  The generic Newton gain conversion can destabilize a loaded stop at 5 ms:
  the vintage dish dryer's cover exceeded 1,000 rad even without contacts.
  With the MJCF reference it peaks at 0.00293 rad, matching MuJoCo/MJWarp.
  `native_options.physics.effective.newton_mjcf_limit_count` counts joints
  filled on the template, not clones or joints already fully authored.
  A remote physics host needs the same source MJCF and includes mounted.

- **Rigid restitution (approximated):** per-collider and sampled or masked
  restitution are mapped to positive-format MuJoCo contact `solref` (time
  constant 0.02 s, damping ratio from the requested coefficient). An explicit
  native `mjc:solref` takes precedence over the USD physics material's
  restitution; an explicit portable body override edits the live version.
  Reading back restitution decodes the positive-format parameter, not the
  ratio of impact and rebound velocities. Near 1, the damping ratio is
  floored at 0.01 (the encoded coefficient saturates at approximately 0.969). Actual rebound depends on the
  contacting pair, impedance and timestep. At 5 ms, the 0.6 m drop measured
  effective restitution **0.170 at a request of 0.9** (absolute error **0.730**).
  The old 10 ms constant produced 0.134; the MuJoCo reference gave 0.268.
  The ledger and `isaac_restitution_reference` in the BuildReport identify
  these as fixture measurements, not a runtime restitution predictor. The
  compiled binding verifies that every body has a shape for body-wide edits;
  runtime-only edits also record the approximation. Supply restitution in
  `[0, 1]`. Host values are checked before upload; device values go straight
  to the device damping conversion without a validation readback.
  Time-varying USD restitution is
  refused: the [3.0.0 Newton schema API](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/api/lab_newton/isaaclab_newton.sim.schemas.html)
  and installed `apply_mujoco_collision` write constant `mjc:solref` values;
  the v3.0.0 release notes do not expose a USD restitution animation path.
- **Internal floating joints (approximated):** three noncolliding parent-frame
  slides and a native quaternion ball implement portable translation, orientation
  and child-local twist. Readback uses a nonnegative quaternion scalar. No Euler
  gimbal singularity remains. The three 1 mg synthetic links add inertia, so this
  is not listed as a native free joint. In the 2 s torque-free fixture, rotational
  energy changed by about 0.34% at both 1.5 rad and π/2 − 0.0001 rad. A floating
  root continues to use root state.
- **Lighting:** upstream hard shadows for a single directional light are
  available in the [Isaac Lab 3.0.0 renderer API](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/api/lab_newton/isaaclab_newton.renderers.html)
  and installed `NewtonWarpRendererCfg`. The 3.0.0 release notes and the
  installed Newton 1.6.1 sensor do not expose per-light visibility for
  independent per-clone light rigs. The portable Warp compositor keeps
  sampled and masked per-clone lighting and drops cast shadows rather than
  drawing a shadow in the wrong direction. Choose RTX if you need occlusion.

A uniform, single-directional-light shadow path remains a separate follow-up:
its 30% native visibility floor has not been calibrated to the portable contract.
