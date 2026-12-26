# Isaac Lab 3

For native settings, see the generated [Newton](native-options/isaaclab-newton.md) and [OvPhysX](native-options/ovphysx.md) option reference. Leave `solver.disable_sensors=false` when using a native IMU or joint wrench; both need quantities computed by the solver.

`unienv-sim-isaaclab` registers two stateful, CUDA-batched backends. They
share the portable scene and state contracts but use different runtimes:

| Physics backend | Native solver | Default renderer | Runtime |
| --- | --- | --- | --- |
| `ovphysx` | OvPhysX | `ovphysx.ovrtx` | Standalone |
| `isaaclab-newton` | Newton with MuJoCo Warp (rigid-only) or MJWarp + experimental VBD proxy (mixed scenes) | `isaaclab-newton.ovrtx` | Standalone; Warp and OptiX are opt-in |

Install Isaac Lab 3.1 in its own Python 3.12 environment. See the
package's README for commands, licences and pinned versions.

The [support matrix](support-matrix.md) is the source for capability and
verification status. Use [remote hosting](../guides/remote-hosting.md) when
pairing OVRTX with a physics runtime that needs its own interpreter.

The package's [validation guide](https://github.com/UniEnvOrg/unienv-sim/blob/main/packages/unienv-sim-isaaclab/VALIDATION.md)
shows how to reproduce the checks with a separate CPU MuJoCo drift anchor.

## Newton: USD assets before world creation

In a standalone process, UniEnv Sim registers Newton's USD schemas before its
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

`ovphysx` keeps native contact offsets unless you set a floor. The floor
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
`already_at_floor` means no write was needed. OvPhysX applies the
floor once, after initialization and before stepping.

More candidate contacts can cost throughput. At N=16 and 5 ms across 15
rooms, the largest slowdown with a 2 mm floor was `office_2@0.5.0`
in OvPhysX (77.4 to 69.4 steps/s, −10.4%).

With native offsets at 5 ms, dropping the A01 mug 120 mm in `kitchen_0@0.4.0`
produced the first contact at 5.72 mm penetration. The mug slid 78 mm
in OvPhysX. With a 2 mm floor, contact starts at 2.01 mm
separation; the mug finishes upright within 0.03 mm of its original height
and 0.12 mm horizontally.

The same 2 mm floor can worsen rest drift. In `dining_2@0.3.0` at 5 ms
(N=16), `bowl_1` on a fixed-base articulated dresser crept up to 12.54 mm
in OvPhysX and was still moving in every clone at 20 s. With native offsets
it settled within 2.25 mm. This is why OvPhysX keeps native offsets by default.

**This is not continuous collision detection.**
For drop-heavy tasks try `options={"timestep": 0.0025}` and verify
representative drops. For a 5 ms control period, take two physics steps if
calling `world.step()` directly.

## Box contacts on Newton

For `newton_contact_pipeline="mujoco"`, Newton now uses the dedicated
MuJoCo Warp box–box collider by default, like `mjwarp`. Generic convex
collision detection can miss all contacts between two almost aligned
boxes, even at the origin. The issue depends on tilt and penetration, not
just clone spacing. In MJWarp 4.1 this switch does not change mesh pairs.
It is independent of `solver.enable_multiccd`.

To restore the upstream generic path, set `options={"newton_nativeccd": True}`
(or `adapter.newton_nativeccd` in the backend's native physics settings).
This boolean defaults to `False`. Do not set it with Newton-generated contacts:
the flag has no effect there and the adapter rejects that combination.
The CPU sidecar inherits the flag; CPU and GPU narrow phases still differ.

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

For smaller rigid scenes `solver.enable_multiccd` defaults to `False`.
Turning it on can improve support for resting convex hulls. In Lab 3.1
probes the worst final penetration (mm, off → on) was 0.26 → 0.15 for a
mug, 0.54 → 0.13 for a bowl, 1.10 → 0.19 for a bottle and 12.2 → 0.58
for a kettle. The cost depends on mesh complexity and contact capacity.
At 1,024 environments on an RTX PRO 6000, step time and process GPU memory
changed as follows (no rendering; these are examples, not sizing bounds):

| Scene | Step, ms (off → on) | Memory, MiB (off → on) |
|---|---:|---:|
| Box on box | 0.278 → 0.277 | 846 → 846 |
| Kettle on support | 1.150 → 1.123 | 1,358 → 1,584 |
| Shadow closing on a fixed YCB marker | 2.874 → 3.145 | 11,414 → 46,198 |

MJWarp 4.1 sizes polygon clipping buffers for the largest mesh and the
whole CCD pool. Newton 1.9 does not expose a separate CCD capacity, so
this pool follows `nconmax` even when few pairs use the mesh path. If you
set a smaller budget, check both the candidate and contact counts and
monitor overflow across the entire task, not just the initial scene.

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

### Passive park slots on OvPhysX

For shared-layout slots of free, single-body objects, OvPhysX batches state
reads and switches. It parks inactive choices at separate offstage poses with
zero velocity and gravity disabled. Activation restores each body's authored
gravity setting. L0 restores and resets use the same switch path. Split,
fixed, jointed or driven choices keep individual writes, as do scenes with
native elements or deformable attachments. For direct forces or native
edits, first obtain `world.native_assets`: this restores the authored flags
and switches back to per-tick parking until the next build. In debug mode,
a full reset warns if a parked body moved and switches that slot back to
individual writes.

### Collisions between fixed bodies

On `isaaclab-newton`, Newton's `kinematic_root_mode="mocap"` represents
eligible fixed props as mocap bodies rather than locked free joints. They
contribute no DOFs, but are not necessarily in the same weld group. A bolted bracket overlapping the fixed base of a robot would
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
`condim`, `gap` and `margin` on the collision prim. The bound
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

Newton 1.9 preserves margins and gaps alongside boxes and meshes with multiCCD
(previously Newton #2106 on
1.6.1). MuJoCo 4.1 removed per-geom `solmix`. The adapter refuses non-default
weights. Use equal mixing or set different priorities if one surface should
dominate. See the [upstream limitations](upstream/isaaclab-newton.yaml).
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

The support losses were observed with MJWarp 3.12 on the earlier
Isaac Lab 3.0 stack. At some nearly flush poses its box-to-convex-mesh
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
retune contacts, margins or capacity to work around this historical issue.

### Pressure on a rigid link

Use [`TactileNode`](../concepts/sensors.md#taxel-region) with the default
`newton_contact_pipeline="mujoco"` on the verified CUDA solver. Like MJWarp,
Newton projects the **last substep's** contact forces into the pad frame and
reports compressive pressure in Pa. A reset or teleport invalidates the affected
rows (NaN); a solved pad with no contact reads zero. This node is unavailable
with Newton-generated contacts, disabled contacts, sleeping, deformables or
OvPhysX. It does not measure deformation.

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
its solver, the adapter runs position-only passes in one scratch MJWarp world.
It samples up to 256 distinct combinations of initial joint positions and park
choices, including row zero and the reference joint posture with row zero's
choices. Other model parameters stay at row zero. This changes neither the
builder's reference state nor the live simulation. Broadphase
candidates (`ncollision`) and narrowphase contacts (`nacon`) are each limited
by `naconmax`. Keep at least the upstream allocation and the MJWarp headroom
`newton_contact_floor = min(256, max(128, 2 × newton_moving_colliders))` per
world. Newton counts only the largest choice of each park slot. The first
allocation starts at 128; if the CPU template needs more, keep MJWarp's
usual rounded capacity. If `4 × max(ncollision, nacon)` exceeds that budget,
the adapter grows it to the next power of two. The same fourfold rule
applies to constraint rows unless `solver.njmax` was supplied.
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
  constraint rows at their respective peaks, or are `None` when skipped.
  For articulated scenes `initial_assignments_sampled` and
  `initial_assignments_total` give the number probed and the distinct total.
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

Newton 1.9 clears overflow flags before each solve. On rigid MJWarp scenes
the adapter counts capacity errors on the device after every substep, including
inside CUDA graphs. Full reset, full reload and close report pending errors,
even without a read. Masked resets leave the counts accumulating on the GPU.
If a loop uses only masked resets, expect warnings at close; use `debug=True`
for immediate checks on `state()` (solver) and `contact_pairs()` (pairs).
In debug mode a masked reset also drains the selected rows. Global errors
cannot be attributed to one row.

## Newton: CPU MuJoCo queries and previews

On a compiled local `isaaclab-newton` rigid world, `world.mujoco_sidecar()`
returns a `MujocoSidecar` backed by the CPU model Newton compiled for MJWarp.
It does **not** translate the scene again or change the running simulation.
Check `world.capabilities.mujoco_sidecar` for backend support. This requires
Lab 3.1.0, Newton 1.9.0, MuJoCo and MJWarp 4.1.0 and Warp 1.20.1, one solver
world per row and no sleeping. Other backends, hosted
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

**CPU solver overrides:** The sidecar sets `mjDSBL_ISLAND` for a whole-world
solve like MJWarp's. MJWarp 4.1 scales convergence by the inverse trace of the
active inertia matrix (`mujoco_warp/_src/solver.py:233–272`), not a static
model statistic. CPU MuJoCo 4.1 no longer needs a `stat.meaninertia` correction.
Use the solver's actual joint and mocap indices, not an assumed six DOFs for
each kinematic root: a moving table and fixed floor under a free ball give
six DOFs **total** and two mocaps.

**Contact timing:** `sync(i)` describes the current state, i.e. *after*
integration if just stepped. A contact readback after `world.step()` describes
contacts at the **start of its last solver substep**, like `d.contact` after
CPU `mj_step`. For one substep, sync first, step Newton once, then compare
that snapshot with the CPU contacts without syncing again. For multiple
substeps the last substep's input is generally not the initial state.

**Active contacts:** raw `d.contact` can include predictions at positive
separation. In MuJoCo 4.1, detection extends to `margin + gap`, but the
force threshold is `margin`. For example, a pair separated by 9.13 mm
may appear with `efc_address == -1` and no force. After position or full
forward, use `[c for c in d.contact if c.efc_address >= 0]` for contacts
included in the solve, as in `world.contact_pairs()`.

**Which contacts to trust:** the sidecar runs CPU MuJoCo's narrow phase.
Use `world.contact_pairs()` with `ContactPairsSpec` for what Newton actually
solved. Even at matching poses, mesh hull contact distances can disagree by
several tenths of a millimetre on individual frames. Historically, on a settled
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
This prevents OvPhysX from assigning its 1 kg and 0.004 kg·m² defaults.
The same rule runs on Newton. It applies on the working stage, before cloning,
after welding, for generated and referenced USD alike. Bodies with colliders
retain native inertia computation, including collider mass and density.

The loaded audit checks native mass and the largest absolute principal moment
against the floor only for the frames selected by this rule. It reports unavailable readback as a coverage gap, not a
pass. This check does not verify cooked PhysX collision geometry or filters.

<!-- generated sharp bits -->

## Fisheye cameras

Use `CameraSpec(..., distortion=Distortion("equidistant", (k1, k2, k3, k4)))` with explicit `Intrinsics`. All four variants render RGB, optical depth, range and labels natively. The adapter shifts both principal-point coordinates by +0.5 for native pixel sampling and authors all coefficients, including zeros. See [camera conventions](../concepts/worlds-and-renderers.md#camera-conventions) and [calibration import](../guides/hosted-assets.md#fisheye-cameras-and-calibration-import).

| Variant | Equidistant coverage | Native rule |
| --- | --- | --- |
| `isaaclab-newton.warp`, `isaaclab-newton.optix` | Full | OpenCV fisheye |
| `isaaclab-newton.ovrtx`, `ovphysx.ovrtx` | Full for square-pixel ideal lenses and accepted KB4 fits; partial otherwise | FTheta when eligible; OpenCV fallback requires θ < 90° |

On OVRTX routes, square pixels (`abs(fx - fy) <= 1e-9 * fx`) allow the public USD FTheta model. The ideal inverse is exact: `θ = radius_px / fx`. For nonzero KB4 coefficients, the adapter fits the inverse quartic over the radius interval covered by valid pixels and accepts it only if the maximum radial error is ≤ 0.3 px. An excessive error triggers a warning and selects OpenCV fisheye, as do unequal focal scales. With `fx = fy = 400` at 1280×720, the ideal lens reaches 105.08° at a corner. For `k1=0.05, k2=-0.01` the fit error is 0.1182 px.

The pipeline intersects native limits with the authored mask and warns with the lost pixel count and fraction. Check `world.build_report()["lens_limits"][camera_name][renderer]` or the output's metadata: `backend_lens_path`, `backend_lens_fit_error_px` for fitted or rejected lenses, and `backend_lens_rule` and `backend_max_angle_deg` for partial coverage. Use that output's `valid` mask, since routes may differ.

OVRTX 0.7 measures ray distance from the optical centre, including off-axis hits. The adapter reports this range directly. Raw FTheta Z is absolute even for rear hits: the portable `depth` is NaN for those hits. For fitted rays forward Z uses native range times the authored KB4 ray's Z component. Use `range` for the full valid image.

## Choose a Newton renderer

```python
world = make_world(scene, physics="isaaclab-newton")  # OVRTX
world = make_world(scene, physics="isaaclab-newton", renderer="warp")
world = make_world(scene, physics="isaaclab-newton", renderer="optix")
```

A camera output can also name `isaaclab-newton.ovrtx`, `isaaclab-newton.warp`
or `isaaclab-newton.optix` explicitly. Missing wheels and unavailable hardware are typed
errors; there is no silent fallback. Physics-only scenes do not load OVRTX.

Install `unienv-sim-isaaclab[newton]` with the NVIDIA package index
(`--extra-index-url https://pypi.nvidia.com`). Isaac Lab 3.1.0 pins
`ovrtx==0.7.0.1794596436` and `ovstage==0.4.0.1794520352`. Both wheels are governed by
the [NVIDIA Software License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/)
and the [Product Specific Terms for Omniverse](https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-omniverse/).
`ovphysx` is not required for Newton rendering. See the [OVRTX 0.7.0 driver requirements](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html).
For installations that cannot use those wheels, `[newton-warp]` and
`renderer="warp"` do not require them.

OVRTX is synchronous by default. Set
`SceneSpec(render=RenderSpec(backends={"isaaclab-newton": {"ovrtx": {"async_rendering": True}}}), ...)`
to pipeline capture. Once primed, frames lag by one capture (not one physics
step); the first capture and the first after reset are fresh. A masked reset
retires and primes the whole tiled camera product, not just the reset rows. The supported
Lab configuration uses a detached OVRTX stage. Leave both
`ISAAC_LAB_OVRTX_USE_OVSTAGE` and `ISAAC_LAB_SHARE_OVSTAGE` unset. In synchronous mode, an explicit camera pose or light edit
invalidates native temporal history. Cameras requested in the same pass are
prepared and captured together. A first capture after a rebuild starts with
fresh history, including when a light snapshot is restored before any capture.

**Lighting:** with OVRTX 0.7, batched cameras support per-environment distant,
point, spot, rectangle and disk lights. Lab assigns cloned camera selectors. The adapter places one light per clone
at its world offset with the corresponding `omni:scenePartition` token and
[the light primvar](https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/scene_partitions.html#lighting).
The primvar alone does not isolate illumination. All clones share one dome.
Tiled RGB is not bit-identical to separate captures. A close-up mixed-colour
rectangle/disk test showed up to 2/255 in a nominally dark colour channel;
the wide-room test showed zero on unlit tiles.

OVRTX uses the native dome as its sky when no separate background is requested. A fixed solid background uses
Lab's camera setting and leaves the dome light intact. Independent texture and
gradient backgrounds are reduced to a colour; per-row colours are not supported.

OVRTX uses the portable latitude–longitude convention: +X at the
central meridian, +Z at the north pole, and positive rotation about +Z. The
native dome reflects longitude relative to that convention, so at build the
adapter reindexes the texels into a separate losslessly compressed EXR. RGB's
build ledger records this as **baked**; the dome's sky, lighting, and rotation
still run natively. The source HDRI is not modified, even when another renderer
uses it in the same scene. The OVRTX installation extras include
`unienv-sim[hdr]` for the conversion. This change does not alter cubemap handling.

#### OVRTX ray offset

OVRTX uses two extra specular or transmission bounces so objects inside glass
remain visible; with two 128×128 RGB and depth cameras in each of 64 environments,
median frame time changed by −0.6% without glass (within noise) and +5.6% with
a filled glass jar.

UniEnv sets `omni:rtx:geometry:rayOffset` once at build: **5 µm** when all
placed entity origins and environment origins are within ±16 m on each axis,
**30 µm** for larger layouts, including many-world scenes that cross that limit.
Surfaces closer together than the offset can disappear behind glass. Moving an
object later does not change the offset. UniEnv sets it and ambient intensity
(**0**) through Lab's `CameraCfg.render_settings` and checks the values on
every product at setup. On a batched render, the adapter also disables
`showAllPartitionsByDefault` on the detached scene's `RenderSettings`:
otherwise a camera can see neighbouring clones across large overlapping floors.
With the automatic offset (`0`),
OVRTX 0.7.0 can darken surfaces near the first camera in a tiled submission.
Large partition bounds trigger this even if the objects expanding the bounds
are outside the view. Two identical views of white boxes under a dome gave
mean RGB 166 and 188 out of 255 after adding four 0.1 mm cubes at the corners
of an 18 m square in each partition. Both views gave 188 with the explicit
offset. OVRTX 0.5.1 did not show that discrepancy.

Single-view RGB can change slightly too. The larger offset exceeds the
float32 spacing at 100 m but is small enough to preserve contact shadows on
sub-millimetre details. It does not change camera clipping, depth or IDs.
Revisit this workaround when the automatic setting passes the large-partition
shading regression on all supported SDKs, including at large world offsets.

#### OVRTX partition bounds

OVRTX 0.7 updates [partition bounds](https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/scene_partitions.html#supported-object-types)
when vertices move. Split cloth replay writes both surfaces directly in world
space, including masked updates. No moving mesh origin is needed.

Keep visible bodies near the workspace. A distant body can expand the partition
bounds enough to displace nearby objects in RGB, depth and IDs (about 1 mm
at 100 km in one scene). On both Isaac Lab backends, the renderer now replaces
inactive slot links with tiny copies below the scene, including in split replay.
This leaves physical parking poses and recorded state unchanged.
In debug mode OVRTX warns once if an active link is more than 10 km from its environment origin.

### Gaussian splats on Newton Warp

For RGB with degree-zero Gaussian splats use `isaaclab-newton.warp`.
Reading 3DGS PLY files requires Open3D: add the `splats` extra to your install,
for example `unienv-sim-isaaclab[newton-warp,splats]`. Neither OVRTX nor
OptiX renders Gaussian splats.

### `isaaclab-newton.optix`

Use an RTX GPU and an OptiX-capable driver. Install
`unienv-sim-isaaclab[optix]` with the NVIDIA package index. The same
Lab 3.1 environment can serve OVRTX, Warp and OptiX (tested with
Newton 1.9.0, Warp 1.20.1 and warp-optix 0.3.3). Choose `renderer="optix"`
explicitly. There is no automatic fallback if the runtime is unavailable.

The [Newton OptiX renderer](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/renderers.html)
runs camera queries eagerly. It supports rigid geometry only: no particles,
deformables or Gaussian splats. It shares Warp's calibrated, unshadowed RGB,
metric depth and label palette. Geometric normals are derived from depth.

Newton gives each OptiX world a cube of half-width *E* centred on the simulation
origin. If a shape's bounding sphere crosses a face, **the whole shape disappears**
until it returns. In a scene with `park` slots we exclude the offstage poses when
sizing this cube at the first draw. Instead, we allow for the largest visible
choice at each slot, double the largest local reach, use at least `env_spacing`,
then add the largest absolute component of all environment origins. Without parked
choices Newton keeps its automatic sizing.

If objects travel far, reserve more space up front, for example
`SceneSpec(..., render=RenderSpec(backends={"isaaclab-newton": {"optix": {"extent": 10.0}}}))`.
This replaces the local allowance with **10 metres from each environment origin**
(not a diameter); *E* still includes the clone offsets. Allow space for each
shape's radius. A warning reports hidden active shapes on full reset, full reload
or close, or on each affected draw with `debug=True`. A separate render-only
world reports at full reload or close; set `UNIENV_SIM_DEBUG=1` in the renderer
process to check each draw.

Larger cells reduce float32 precision. For a close-up of a mug at 1,024 environments
and 4 m spacing (maximum origin offset 124 m), we measured these maximum depth
differences from Warp on shared interior pixels, excluding silhouettes and
neighbouring depth jumps over 5 mm:

| *E* (m) | 125 | 128 | 250 | 500 | 1,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Maximum difference (mm) | 0.51 | 0.51 | 1.13 | 2.43 | 2.78 |

These are measurements, not bounds. A ray at the mug rim can switch to the far
wall of the mug. In a two-box view across 256 environments, the maximum on all
shared hits was 0.93 mm at *E* = 120.78 m (4 m spacing) and 0.21 mm at *E* = 30.78 m
(`options={"env_spacing": 1.0}`). Only reduce spacing if the scene fits.

#### Newton renderer comparison

One 128 × 128 RGB + depth camera per environment on an RTX PRO 6000 Blackwell
Max-Q, with four boxes or four 5,120-triangle spheres on a table. Each cell
shows **ms per batch / MiB**: the median of 30 synchronized renders after 10
warm-ups, then resident GPU memory for the whole process, including physics.
One object moved between draws; pose writes and setup were not timed.

| Scene | Environments | Warp | OptiX | OVRTX |
| --- | ---: | ---: | ---: | ---: |
| Boxes | 64 | 1.15 / 910 | 1.53 / 1,290 | 15.73 / 4,634 |
| Boxes | 256 | 1.76 / 1,324 | 1.87 / 1,704 | 21.97 / 6,105 |
| Boxes | 1024 | 9.38 / 2,984 | 8.66 / 3,364 | 56.00 / 12,384 |
| Meshes | 64 | 1.17 / 910 | 1.51 / 1,290 | 15.42 / 4,634 |
| Meshes | 256 | 2.30 / 1,324 | 1.93 / 1,704 | 20.82 / 6,105 |
| Meshes | 1024 | 11.33 / 2,984 | 8.72 / 3,364 | 59.02 / 12,384 |

Here Warp used the least memory, OptiX was fastest at 1,024 environments,
and the default OVRTX traded time and memory for physically based shading.

## OvPhysX

```python
world = make_world(scene, physics="ovphysx")  # OvPhysX + OVRTX
```

Install `unienv-sim-isaaclab[ovphysx]` in a separate Python 3.12 environment
with `--extra-index-url https://pypi.nvidia.com` and a supported RTX driver.
The extra uses Isaac Lab 3.1.0's `ovphysx` and `ovrtx` extras and their pinned
wheels (`ovphysx==0.8.1.45833638316`, `ovrtx==0.7.0.1794596436`,
`ovstage==0.4.0.1794520352`). These packages carry the NVIDIA Software License
Agreement and Product Specific Terms for Omniverse linked above. No renderer silently takes OVRTX's place.

Set `physics.backends.ovphysx.ovphysx` to override native `OvPhysxCfg`
settings. For example, `{"solver_type": "PGS"}` chooses PGS (0) instead
of TGS (1). Omit `solver_type` or use `None` to preserve the stage setting.
The adapter builds a native USD scene, including portable collisions and drives. Rigid assets use native
clone replication; deformables load all authored clone meshes. OVRTX's
intrinsics, RGB, metric depth and label formats are the same as on Newton.
The normal pass derives camera-space geometric normals from depth.

The [Lab 3.1.0 OvPhysX concept](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/physics-backends/ovphysx.html),
[renderer concept](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/renderers.html)
and [release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.1.0)
cover the standalone runtime, OVRTX, cloning, sensor and deformable paths. The
installed `isaaclab_ov.physics.OvPhysxManager` publishes rigid poses and
cloth/volume points through its scene-data provider. The adapter uses the
Isaac Lab `setup_deformable_body` path for pretriangulated or
tetrahedralized meshes and checks the native rest mesh before exporting state.

In the OvPhysX volume self-contact probe (2 mm radius, 0.25 m/s approach),
4 and 8 mm start gaps produced the same interpenetration with contact on
and off. At 10 mm contact reduced but did not prevent penetration; at 12
and 16 mm the minimum face-to-face gap was +2.44 mm. Six radii was the
smallest tested start gap that stayed clear, not a universal threshold.

**OvPhysX sharp bits.** The portable `BodyProperties` mass path remains available.
Friction and restitution can be authored in USD or sampled during scene setup and
reset. Explicit per-row runtime material reads/writes are disabled by default.
`options={"runtime_materials_on_cpu": True}` opts into synchronous transfers of
shape buffers, indices, values, and results; do not use it in a control loop.
The build report records the opt-in.

OvPhysX shares identical static physics materials from exported colliders
outside the replicated environment roots. This preserves collision geometry
names and bindings by shape. Runtime edits use copy-on-write: editing one
shape does not change siblings or other environments. Distinct edited values
can still exhaust the PhysX 64K material table. Prefer one value per link or
environment over per-shape randomisation, or reduce the number of environments.
A failed write can be partially applied; reset or rewrite before continuing.

Large park slots can trigger a PhysX patch-buffer warning during Lab warm-up,
before the first placement separates inactive choices. With 16 YCB choices
in 1,024 environments, the first 100 steps after placement matched a run with
`gpu_max_rigid_patch_count=2097152` (identical poses, velocities and contact
presence). Overflow **during stepping** is different: increase the buffer and
check the rollout again.

For recordable native range sensors, an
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

Both backends import the cached canonical cloth triangles and volume tetrahedra, and
transfer `(N, V, 3)` position and velocity in portable world coordinates. Isaac Lab's
clones use translated native origins; these do not enter state. OvPhysX verifies native
simulation, collision and rest data against the authored mesh. Unexpected topology is
refused, not silently re-tetrahedralized or compacted. This says nothing about matching
dynamics across solvers.

| Backend | Representation | State | Attachments | Self-collision | Two-way rigid contact | Rendering |
| --- | --- | --- | --- | --- | --- | --- |
| OvPhysX | Volume | Exact | Native, fixed bind pose | Approximated, gap-limited | Native | Approximated fused OVRTX RGB/depth/IDs and depth-derived normals (visibility) |
| OvPhysX | Cloth | Exact | Native, fixed bind pose | Native, rest-neighbour filter | Native | Approximated fused OVRTX RGB/depth/IDs and depth-derived normals (visibility) |
| OvPhysX | Rod | Refused | Refused | Refused | Refused | Refused |
| Newton | Volume | Exact | Mapped fixed targets; approximated driven pins | Native, shared scene settings | Approximated, lagged proxy | Approximated OVRTX RGB/depth/IDs and depth-derived normals (visibility). Warp RGB/depth/normals, IDs refused |
| Newton | Cloth | Exact | Mapped fixed targets; approximated driven pins | Native, shared scene settings | Approximated, lagged proxy | Approximated OVRTX RGB/depth/IDs and depth-derived normals (visibility). Warp RGB/depth/normals, IDs refused |
| Newton | Rod | Approximated | Native position pins on fixed mounts | Native, per cable | Approximated, lagged proxy | Mapped RGB/depth/normals/IDs |

- **OvPhysX:** explicit vertex IDs bind to an exposed rigid/robot link at its authored offset.
  Driven links follow the constraint; a fixed single-body mount stays at its bind pose.
  A root-pose write that moves that fixed mount is refused.
  Mount, initial joints and deformable pose must determine one fixed bind configuration.
  Self-collision uses the native PhysX rest-neighbour filter. The rest offset is the
  requested radius (2 mm by default with self-collision enabled); the filter and
  contact offsets are twice the radius.
  Volume self-contact is gap-limited; see the [OvPhysX probe](#ovphysx).
- **Materials:** PhysX volume uses Young's modulus and Poisson's ratio directly. PhysX
  cloth maps isotropic integrated membrane stiffness through thickness; independent
  stretch/shear combinations that cannot be represented are refused. Newton volume
  maps E/ν to Lamé moduli; Newton cloth maps areal density and substitutes triangle
  elastic/area terms and an edge bending term. The latter is an approximation, not an
  equivalent constitutive law. A Newton scene must share rigid-contact friction and,
  if nodal self-contact is enabled, the self-contact flag and radius.
  For cloth with explicit `contact_thickness`, Newton uses half the value for
  rigid-contact particle radius but **all** of it for VBD self-contact distance.
  Isaac Lab 3.1 exposes that distance as `particle_self_contact_radius`; its
  detection query margin is twice that distance. A legacy `radius` instead
  supplies both radii unchanged. Do not mix the modes in a self-contact scene.
  PhysX uses half the explicit thickness for its collision rest offset.
- **Newton coupling:** Isaac Lab 3.1 ships experimental-public `CouplerProxyCfg` in
  `isaaclab_newton.physics.coupling`. In a mixed scene, MJWarp owns rigid bodies and retains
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
  elastic settings. Lab's 3.1.0 `CableMaterialCfg` has no damping fields; the
  Newton USD schema 0.9.0 exposes them, and the adapter applies the requested
  damping to stretch, shear, bend and twist. Fixed mounts use Newton's
  `PhysicsAttachment` import. A single hard endpoint pin is **refused** in Lab
  3.1: an endpoint ball joint breaks `CableObject`'s required free-root
  topology. Pin an interior vertex or clamp the first or last two vertices.
  The clamp fixes the end direction as well as its position, unlike a hinge.
  In a 120-tick probe the interior pin drifted at most 4.28 µm and the
  two-vertex clamp 5.74 µm.
  Articulated and moving cable mounts remain refused because the importer has
  no verified reaction path through the MJWarp/VBD proxy. Set `self_collision=True`
  to enable nonadjacent capsule contact. Disabling self-contact (the default)
  does not disable contact with rigid bodies.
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
- **Rendering:** Fused OVRTX draws live Newton USD geometry with RGB, metric depth and
  labels for cloth, volume and rods; normals are approximated from depth.
  The USD Preview Surface retains the authored cloth and volume colour.
  Fused Warp draws RGB, metric depth and normals for cloth, volume and rods;
  Warp draws authored colours but drops deformable opacity. With culling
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

  Fused OVRTX defaults to native smooth shading on cloth and volume. The render
  mesh uses the USD Catmull–Clark scheme with an explicit refinement level of
  zero: RTX interpolates shading normals, but does not subdivide the triangles.
  No adapter-computed normals are uploaded. To see the individual facets, set
  `render_options={"isaaclab-newton": {"deformable_shading": "flat"}}`.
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

### Upstream checks at Isaac Lab 3.1.0

The [3.1.0 release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.1.0)
list VBD, rigid/deformable coupling, Warp cameras and cable examples. The versioned
[deformables and cables](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/deformables.html)
concept and [deformable object how-to](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/how-to/run_deformable_object.html)
cover the asset paths.

The versioned [cable collision](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/deformables.html#cable-collision)
and [cable limitations](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/deformables.html#cable-limitations)
sections describe non-adjacent segment contact, position-only ball pins, and no Lab cable
material damping fields. `NewtonCurvesDeformableMaterialAPI` in Newton USD Schemas
0.9.0 and Newton 1.9.0 cable material import supply the damping mapping. The adapter sets
`newton:selfCollisionEnabled` on `BasisCurves` before Newton imports the stage;
Lab's `CableCfg` does not expose this per-curve switch. The installed `CableObject`
validates an unwelded articulation with exactly N−2 cable joints for N vertices.
Multiple pinned positions are not equivalent to a native end fitting. The
[VBD guide](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/how-to/solver_tuning_vbd.html#newton-vbd-proxy-coupling)
and [coupled solvers concept](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/coupled_solvers.html)
locate `isaaclab_newton.physics.coupling` and state the contact-sensor restriction, which
is also implemented by the installed coupling manager. The adapter does not use
experimental ADMM attachments or expose a general inter-solver attachment.

The versioned [renderers concept and examples](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/renderers.html)
and [camera output guide](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/sensors/camera.html)
list Warp segmentation in general, not per-deformable identity. The installed
Newton 1.9.0 ray tracer broadcasts one synthetic triangle hit ID for soft meshes;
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
| Newton proxy | [MuJoCo sag and drape](../design/data/isaac-deformables/isaaclab-newton-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-newton-volume.json) |

Case relative RMSE before → after:
Newton sag **27.74 → 5.08%**, drape **4.97 → 5.37%**, compression
**47.58 → 10.02%**, bounce **7.03 → 9.38%**, and rod cantilever
**72.17 → 59.06%**. The Newton cloth and rod fits did not converge within the
budget. The cloth case channels are below 10%, but the fit trades a little drape
accuracy for sag. The rod remains above the application gate.
The worst held-out volume channel was **32.32%** on Newton.
The volume fit does not pass the application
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
| Newton volume | `k_mu=8000,1200,32000`, `k_lambda=8000,1200,32000` |
| Newton rod | `stretch_stiffness=20000,1000,1000000`, `bend_stiffness=20000,100,1000000`; [MuJoCo cantilever report](../design/data/isaac-deformables/isaaclab-newton-rod.json) |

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
  refused: the [3.1.0 Newton schema API](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/api/lab_newton/isaaclab_newton.sim.schemas.html)
  and installed `apply_mujoco_collision` write constant `mjc:solref` values;
  the v3.1.0 release notes do not expose a USD restitution animation path.
- **Internal floating joints (approximated):** three noncolliding parent-frame
  slides and a native quaternion ball implement portable translation, orientation
  and child-local twist. Readback uses a nonnegative quaternion scalar. No Euler
  gimbal singularity remains. The three 1 mg synthetic links add inertia, so this
  is not listed as a native free joint. In the 2 s torque-free fixture, rotational
  energy changed by about 0.34% at both 1.5 rad and π/2 − 0.0001 rad. A floating
  root continues to use root state.
- **Lighting:** upstream hard shadows for a single directional light are
  available in the [Isaac Lab 3.1.0 renderer API](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/api/lab_newton/isaaclab_newton.renderers.html)
  and installed `NewtonWarpRendererCfg`. The 3.1.0 release notes and the
  installed Newton 1.9.0 sensor do not expose per-light visibility for
  independent per-clone light rigs. The portable Warp compositor keeps
  sampled and masked per-clone lighting and drops cast shadows rather than
  drawing a shadow in the wrong direction. Choose OVRTX if you need occlusion.

A uniform, single-directional-light shadow path remains a separate follow-up:
its 30% native visibility floor has not been calibrated to the portable contract.
