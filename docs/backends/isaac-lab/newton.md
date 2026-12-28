# Isaac Lab: Newton physics

Contacts, solver settings, collider limits and CPU previews for `physics="isaaclab-newton"`. Start with the [Isaac Lab overview](../isaac-lab.md) for installation and the choice between Newton and OvPhysX.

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
dominate. See the [upstream limitations](../upstream/isaaclab-newton.yaml).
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

Use [`TactileNode`](../../concepts/sensors.md#taxel-region) with the default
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
