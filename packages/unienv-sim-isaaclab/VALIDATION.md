# Isaac Lab 3 validation

Measured with Isaac Lab 3.0.0, Isaac Sim 6.2.0.0 (Kit), Newton 1.6.1,
MuJoCo Warp 3.12.0, and NVIDIA driver 595.99.02. The Newton checks ran on an
RTX 3080 (physical GPU 1); Kit ran on an RTX PRO 6000 Blackwell (physical GPU 0)
after the RTX 3080 Kit run timed out before its first frame. Do not treat the
3080 result as a disqualification of the hardware. See [README.md](README.md)
for pinned packages and installation. Throughput numbers below are historical.

## Reproduction

Use one live Kit process at a time. The source directories go first on
`PYTHONPATH` when the environment's editables point to a different checkout.
Run from the repository root, with an installed CPU MuJoCo plugin available in
`CPU_ANCHOR_PYTHON`. Select the target GPUs for the host before testing.

```sh
export CUDA_DEVICE_ORDER=PCI_BUS_ID PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH="$(printf '%s:' "$PWD"/packages/*/src)${UNIENV_SRC:-$PWD/../UniEnvPy}${PYTHONPATH:+:$PYTHONPATH}"
: "${CPU_ANCHOR_PYTHON:?Set to the Python interpreter in the MuJoCo 4.x environment}"
mkdir -p build
pkg=packages/unienv-sim-isaaclab
run_isaac() (
    backend=$1; shift
    case "$backend" in
        isaaclab)
            export OMNI_KIT_ACCEPT_EULA=YES  # only if you accept the EULA
            export CUDA_VISIBLE_DEVICES="${KIT_GPU:-0}"
            export XDG_CACHE_HOME="$PWD/build/isaac-kit-cache"
            export WARP_CACHE_PATH="$PWD/build/isaac-kit-warp-cache"
            env_name=unienv-sim-isaac ;;
        isaaclab-newton)
            export CUDA_VISIBLE_DEVICES="${NEWTON_GPU:-1}"
            export WARP_CACHE_PATH="$PWD/build/isaac-newton-warp-cache"
            env_name=unienv-sim-newton ;;
        *) return 2 ;;
    esac
    export UNIENV_ISAAC_BACKEND="$backend"
    micromamba run -n "$env_name" python -u "$@"
)
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" -m pytest -p unienv_sim.conformance.pytest_plugin \
        packages/unienv-sim/src/unienv_sim/conformance "$pkg/tests" --backend "$backend" \
        --drift-anchor mujoco --anchor-subprocess --anchor-python "$CPU_ANCHOR_PYTHON" \
        --report "build/$backend.json"
    # Kit's fast shutdown can replace pytest's process status. Check the report.
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["counts"]); sys.exit(r["exit_code"])' \
        "build/$backend.json"
done
```

## Conformance coverage

| Backend | Shared pass / skip | Plugin pass / skip | Failures |
| --- | ---: | ---: | ---: |
| `isaaclab` | 62 / 64 | 32 / 5 | 0 |
| `isaaclab-newton` | 66 / 60 | 35 / 2 | 0 |

Raw reports: [PhysX/RTX](../../docs/backends/reports/isaaclab.json) and
[Newton/Warp](../../docs/backends/reports/isaaclab-newton.json). Both full suites
used CPU MuJoCo 4.0.1 as a separate drift anchor. The committed nightly baseline
passes for both backends without new or regressed metrics. The final core suite
ran 342 tests successfully with 6 skips (headless CUDA/Docker-dependent cases).

Both reports are from the clean, full suite after reconciling main through
`f3e6693`. The recording portability fixture now uses a real articulation rather
than an empty MJWarp model. Earlier Kit attempts encountered CUDA/Vulkan
allocation errors and PhysX CPU fallback under GPU contention; the final full
suite passed on GPU 0 after GPU memory became available. The
[focused reconciliation run](../../docs/backends/reports/isaaclab-reconciliation-drift.json)
also passed both new actuator tests and both drift scenes. The earlier
[focused drift report](../../docs/backends/reports/isaaclab-drift.json) contains
six passes, including four damping/joint-dynamics tests.

The bounce test measures the maximum upward speed after impact, not a
coefficient readback. With a requested restitution edit of 0.95, PhysX went from
0.00605 to 1.49289 m/s; Newton refused the write and the repeated control drop
still rebounded at 0.228392 m/s. Newton also refuses authored nonzero restitution and hard
physical joint velocity limits. The prismatic and revolute probes cover SI
armature, breakaway/sliding friction and the PhysX physical speed cap.

Both stacks passed spring-rest and passive damping probes; Newton additionally
passed fixed-tendon limits and a dead-zone spring interval. A PhysX prototype
accepted the tendon limit properties but did not enforce the expected tendon
coordinate. PhysX therefore refuses the limit form instead of accepting a
simulator readback as proof. The F/T test checks a live articulated cut,
rotated/offset frame, wrench sign, masked reset and the moment arm. Newton
checks implicit-servo effort from the solver, not commanded torque.

**Kit mimic schema:** With main's `a6d1e70` branch selecting solely
`PhysxMimicJointAPI`, the Kit `test_tendon_and_coupling` follower stayed at
`5.28e-8 m` for `0.03` and `0.06 m` leader commands. Restoring the registered
`NewtonMimicAPI` where available passes that behavioral test on Kit 6.2 and
Newton. The legacy schema is retained only when the Newton schema is not
registered. This is a correctness fix independent of the performance changes.

Sampled COM, full inertia, armature, friction, damping, gain, effort and
control-limit tests check motion; the masked tests also check unchanged
neighboring draws and motion. Warp row lighting is checked on pixels and leaves
the unedited neighbor bitwise unchanged. An RTX prototype used one UsdLux
distant light per clone, with light-link collections verified by USD membership.
Editing one row still changed the neighboring tile (maximum delta 236/255),
so RTX row-local lighting remains refused. On RTX, ranked inherited MDL makes a
native green emissive panel, the portable emissive option makes a red panel and
an unlit control stays dark. The shared ranked-material probe checks metallic
selection. Warp splat RGB is checked for asymmetric projection, color in both
rows, and occlusion by a dark rigid object. Geometry AOVs from the Warp splat
route are refused, not reused as rigid depth or IDs.

### Skips and scope

- Both suites skip the 15 unadvertised deformable/particle cases, two optional
  cuRobo tests (no `--curobo`), two native debug-pass cases, the single-suite
  cross-renderer ID check, internal floating joints, the aggregate extension
  inventory, and sampled collider coefficients and actuator velocity clamps.
  The expanded suite also skips checks specific to the MuJoCo family, unadvertised
  native checkpoints, and unadvertised runtime visual material edits.
  The inventory skip is not a test of every declared extension; the focused
  sensor, projection and material tests above are the evidence.
- RTX additionally skips row-local lighting, geometric normals, native
  planar coordinates, Gaussian splats, and native Range, JointTorque and
  Tactile. Newton additionally skips native spot and textured IBL, native
  tactile and the partial-light refusal case (all of its implemented lighting
  inputs are row-local). There is no derived ForceTorque, JointTorque or
  Tactile on either adapter. Plugin-only skips identify the other stack or a
  geometric normals requirement in the JSON.
- No claim for native topology slot swaps, deformables, tactile, or fused
  Newton+RTX. Hosted RTX is the separate process pairing. No new render FPS
  or environment-step benchmarks were run on the shared GPU.

### Measured CPU MuJoCo drift

Isaac Lab 3 uses MuJoCo 3.12 for its packaged GPU solver; the CPU plugin uses
MuJoCo 4.x. The conformance kit runs the anchor in the CPU interpreter via
`--anchor-python`, so no packages need replacing. The drift test uses a
sine position-target trace for the two-link arm (50 samples, 1 s) and a box drop
(30 samples, 0.6 s) from identical initial states. Sample period 20 ms. Entries
are RMS / max absolute;
root translation and twists use vector norm and quaternion differences are
shortest angles. Static floor and fixed arm root had zero drift.

| Signal | PhysX vs CPU MuJoCo 4.0.1 | Newton vs CPU MuJoCo 4.0.1 |
|---|---:|---:|
| Arm joint position, rad | 0.001030 / 0.002041 | 0.001341 / 0.002439 |
| Arm joint velocity, rad/s | 0.007544 / 0.016931 | 0.012548 / 0.026963 |
| Box translation, m | 0.001405 / 0.004977 | 0.0004107 / 0.001228 |
| Box rotation, rad | 1.963e-6 / 8.287e-6 | 2.775e-7 / 1.022e-6 |
| Box linear velocity, m/s | 0.04784 / 0.22002 | 0.01530 / 0.07888 |
| Box angular velocity, rad/s | 0.002605 / 0.002812 | 7.871e-6 / 2.769e-5 |

#### PhysX joint-dynamics ablation

The stock drift arm has nonzero joint damping (shoulder 0.20, elbow 0.15
N·m·s/rad), but zero armature and dry friction. The supplemental arm uses the
same trace and adds 0.006/0.003 kg·m² armature and 0.25/0.15 N·m dry friction
(shoulder/elbow). For each arm the MuJoCo anchor retains all of that arm's
parameters. Only the candidate's mapping is ablated. Both anchors step at
2 ms; PhysX steps at 5 ms unless noted. RMS is over both joints at the 50
control ticks. GPU 0 was quiet for these short probes.

| PhysX path | Stock position RMS, mrad | Stock velocity RMS, mrad/s | Supplemental position RMS, mrad | Supplemental velocity RMS, mrad/s |
| --- | ---: | ---: | ---: | ---: |
| None of the three mappings | 2.511 | 19.933 | 5.905 | 42.077 |
| Armature only | 2.511 | 19.933 | 5.919 | 40.780 |
| Dry friction only | 2.511 | 19.933 | 2.423 | 25.811 |
| Native passive viscous damping only | 1.613 | 7.177 | 2.415 | 25.993 |
| All three, native passive viscous damping | 1.613 | 7.177 | 1.366 | 11.663 |
| Native passive viscous damping at 2 ms | 1.149 | 8.112 | — | — |
| Native passive viscous damping at 1 ms | 1.011 | 8.434 | — | — |
| Separate explicit `-d*qvel` effort at 5 ms | 1.052 | 8.718 | — | — |
| Summed damping in the uncapped position drive at 5 ms | **1.030** | **7.544** | — | — |

The drift regression came from moving damping out of the implicit drive into
PhysX's separate viscous-friction path, not from a duplicate coefficient:
readback showed drive damping 3/6 and separate viscous coefficients 0.20/0.15.
Timestep changes affected the result but did not explain the difference between
paths at the same timestep. For an uncapped position drive with zero target
velocity, the sum of actuator and passive damping is the same force law, so
the adapter now selects that **exact** mapping. With a finite/sampled effort cap,
a velocity target, an explicit actuator, or no drive, damping stays in the
native passive channel: otherwise the servo cap would clip the passive force
or the velocity command would spuriously feed it into the drive. Tests check
uncapped, capped, velocity-target and masked sampled-damping behavior. The
nightly drift checker passes with no regressions or unbaselined observations
against the original, unchanged baseline.

For a manual trace comparison independent of the RPC path:

```sh
"$CPU_ANCHOR_PYTHON" "$pkg/examples/validate.py" --backend mujoco --trace build/mujoco-trace.json
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" \
        --compare build/mujoco-trace.json "build/$backend-trace.json"
done
```

## Historical probes and performance

The benchmarks, Menagerie loads and hosted smoke tests below were measured at the
original Isaac integration, before the stricter parity checks. They were not
rerun in this pass. In particular, Newton now refuses authored nonzero
restitution and physical joint speed caps, even when an old load appeared to work.

## Cold and warm launch

Cumulative seconds from process start, two clones at 64×48, with RGB, optical
axis depth, native segmentation and normals enabled in the **upstream** probe
(not the advertised plugin outputs). Warm reuses caches, not the same process.
Cold launch includes first-use compilation and is not a distribution of times.

| Native physics and renderer | Caches | Launch | Clone/reset | First three frames |
|---|---|---:|---:|---:|
| PhysX + Kit RTX | First launch | 229.61 | — | — |
| PhysX + Kit RTX | Fresh XDG and Warp caches; installed Kit caches retained | 8.48 | 11.61 | 23.10 |
| PhysX + Kit RTX | Same caches, next process | 12.03 | 15.51 | 16.06 |
| Newton + Warp, no Kit | Cold | 2.02 | 65.89 | 96.13 |
| Newton + Warp, no Kit | Warm | 1.93 | 5.66 | 6.94 |
| Newton + Kit RTX (probe only) | Warm Kit, first hybrid run | 9.59 | 62.02 | 86.19 |

The first Kit run ended after launch due to a post-launch import error, so
there is no reset or frame time for a completely fresh install. The repeat
isolated `XDG_CACHE_HOME` and `WARP_CACHE_PATH` without touching Kit's
installation caches. First frames were slower on the fresh-cache run even
though the measured launch itself was faster. Another warm run of the probe
yielded 10.63 / 12.60 / 12.95 s for Kit and 1.78 / 5.68 / 7.74 s for Newton.
Reproduction: run the following twice on a fresh install or
with isolated caches (`XDG_CACHE_HOME`, `WARP_CACHE_PATH`, and separately Kit's
user/cache directories; do not remove shared caches). No other Kit process
should be running in the selected environment.

```sh
run_isaac isaaclab "$pkg/examples/probe_runtime.py" isaacsim_physx rtx
run_isaac isaaclab-newton "$pkg/examples/probe_runtime.py" newton_mjwarp warp
run_isaac isaaclab "$pkg/examples/probe_runtime.py" newton_mjwarp rtx
```

## Hosted RTX pairing

MuJoCo 4.0.1 and kit-less Newton both passed a split-render smoke test with the
Kit host: two clones, three physics steps, depth and visual IDs for only row 1,
then a runtime camera move changed that row's pixels. Install only the plugin
declaration (no Isaac dependencies) in the CPU task environment, or put the
source and entry-point metadata on `PYTHONPATH`. Use the same core revision in
both processes. Run with `OMNI_KIT_ACCEPT_EULA=YES` only if you accept the EULA:

```sh
"$CPU_ANCHOR_PYTHON" "$pkg/examples/hosted_rtx.py" --kit-python "$KIT_PYTHON"
run_isaac isaaclab-newton "$pkg/examples/hosted_rtx.py" \
    --physics isaaclab-newton --kit-python "$KIT_PYTHON"
```

## Menagerie robots

MuJoCo Menagerie `526cc497b73413ecd990200b926be9357c6e6b26`; four clones,
`Asset.load` → USD export → build → 24 physics steps → reset rows 1 and 2.
Reset rows matched initial states (absolute tolerance 2e-5) and the other
rows were bitwise unchanged. No actuator policies or visual fidelity assertions
were used in this test.

| Model | Joints / links | PhysX | Newton / Warp | Newton / RTX probe |
|---|---:|---|---|---|
| Franka FR3 | 7 / 10 | Pass | Pass | Pass |
| Franka Panda, hand removed (upstream `panda_nohand.xml`) | 7 / 10 | Pass | Pass | Pass |
| Franka Panda with hand | 9 / 12 | Pass | Pass | Pass |
| Universal Robots UR5e | 6 / 8 | Pass | Pass | Pass |
| Universal Robots UR10e | 6 / 8 | Pass | Pass | Pass |
| Unitree Go2, floating root | 12 / 13 | Pass | Pass | Pass |
| Robotiq 2F-85 | 8 / 15 | Pass | Pass | Pass |
| Robotiq 2F-85 v4 | 6 / 12 | Pass | Pass | Pass |

```sh
git clone https://github.com/google-deepmind/mujoco_menagerie.git build/menagerie
repo=$PWD/build/menagerie
git -C "$repo" checkout --detach 526cc497b73413ecd990200b926be9357c6e6b26
# The core importer with MuJoCo 3.12 sees bare mesh paths after parsing these
# MJCFs, not the original compiler meshdir. Add aliases in this test clone.
for model in franka_fr3 franka_emika_panda robotiq_2f85 robotiq_2f85_v4; do
    (cd "$repo/$model" && for mesh in assets/*; do ln -s "$mesh" "${mesh##*/}"; done)
done
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --menagerie "$repo"
done
```

## Throughput and VRAM

Two-link articulated arm. Physics timings exclude state reads, target writes,
build and warm-up. Each timed configuration runs 200 native physics steps
(5 ms simulated time per step) after 25 warm-up steps, with CUDA synchronization
at timing boundaries. Environment-steps/s is batch steps/s times the number of
clones. Results are single runs on a shared GPU, not peak values or scaling
guarantees. NVML values are per-process resident MiB at the end of the sample
(not peak, incremental, or isolated power-of-two allocation sizes); the same
process runs the configurations in order and can retain allocations.

| Envs | PhysX env-steps/s | PhysX MiB | Newton (kit-less) env-steps/s | MiB | Newton (Kit) probe env-steps/s | MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 212 | 5,490 | 4,198 | 750 | 2,735 | 3,182 |
| 64 | 11,516 | 6,194 | 259,903 | 750 | 208,672 | 3,182 |
| 1,024 | 216,981 | 6,324 | 3,412,541 | 910 | 3,584,565 | 3,342 |
| 4,096 | 859,300 | 6,720 | 12,257,787 | 1,486 | 12,139,528 | 3,918 |

Render measures RGB only, one camera per env, including one physics step per
batch, 10 warm-up batches and 25 timed batches. RTX and Warp use different
shading, so these are pipeline rates, not a comparison at equal image quality.
The two registered backends were remeasured with the final linear RTX setup.
The conformance run shared GPU 0 during these timings; they are useful for
ordering and scale, not isolated peak rates. The hybrid timings are from a
separate shared-GPU probe with the same linear RTX setup. The hybrid
is **not registered**: its in-process fused RTX path also produced black
frames in the grey-card lighting test and failed camera/segmentation checks.
Its timings show the throughput of the probe, not verified sensor output. A
separate hosted Kit renderer is the supported way to pair RTX with Newton.
None of the measurements include segmentation conversion. `images/s = batch fps × envs`.

| Envs | Resolution | PhysX / RTX fps | MiB | Newton / Warp fps | MiB | Newton / RTX probe fps | MiB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 64×64 | 21.40 | 6,328 | 244.62 | 1,294 | 40.54 | 4,030 |
| 16 | 64×64 | 14.90 | 6,320 | 244.51 | 1,300 | 47.20 | 4,035 |
| 64 | 128×96 | 15.15 | 6,630 | 197.88 | 1,412 | 34.42 | 4,338 |
| 16 | 320×240 | 33.53 | 6,887 | 268.89 | 1,476 | 31.13 | 4,813 |

## Bounded performance pass

After review fixes the full suites passed 99 Kit / 106 Newton tests
(69 / 62 skipped). Both reports cleared the nightly drift gate with no
unbaselined metrics. The core had 330 passes, six skips and ten deselections;
strict MkDocs build passed with the shared theme. Full-suite peak RSS / sampled
GPU memory were 10,392,944 KiB / 7,092 MiB for Kit and 2,701,716 KiB / 412 MiB
for Newton. The historical reports linked above remain distinct from this pass.

The comparison is against `eb2e9e6` (main before the performance commits).
Ranges below are warm synchronized per-process medians in an A/B/B/A run; the
IMU row is a separate paired run. These are wall times, not GPU kernel times.
The control step includes four 5 ms physics ticks, target dispatch, and a
joint observation. The 256-row fixture is one two-DOF arm per row.

| Newton path | Before (ms) | After (ms) |
|---|---:|---:|
| 256-row control step | 2.25–2.30 | 1.67–1.68 |
| Native-lifecycle `world.step`, one tick | 0.323–0.328 | 0.324–0.326 |
| Cold canonical state | 0.234–0.246 | 0.142–0.151 |
| Full write | 0.773–0.803 | 0.768–0.793 |
| Half-row write | 0.830–0.868 | 0.864–0.893 |
| Set finite position targets | 0.583–0.619 | 0.345–0.353 |
| Half-row reset | 2.87–3.63 | 2.31–2.38 |
| Differential IK, 12 iterations | 63.00–67.79 | 50.04–54.19 |
| 64-row native IMU read, no step | 4.151 | 1.127 |
| 16-row hosted control, 6 → 1 RPC | 7.71–8.21 | 4.83–5.25 |
| Synchronous recording, 1 selected row of 16 | 3.29–3.64 | 3.66–3.70 |
| Synchronous dense recording, 16 rows | 17.64–35.69 | 22.18–22.40 |

An independent A/B run measured 9.80–9.95 → 4.36–6.49 ms hosted, and
18.0–19.1 → 16.6–17.6 ms for dense recording. Neither a write-state gain
nor a recording regression reproduced. Sparse recording transfers only
selected state rows and requested observation fields; the sparse and dense
row data agree across masked reset. These timings do not show a recording
throughput gain; synchronous per-episode HDF5 writes still dominate the dense
fixture. GPU packing and background-writer prototypes were removed.

A synchronous CUDA validity check remains for public device inputs, so invalid
arrays raise before mutation without poisoning the CUDA context. No solver
substeps or engine code are changed. Native IMU orientation uses the solver's
quaternion sign; `q` and `-q` represent the same orientation.
A 16-row Warp camera ablation
measured 3.80 → 2.15 ms without the redundant static pose upload, with identical
pixels and depth changing correctly as geometry moved. Split RTX stages all
link transforms in one transfer and reuses USD ops: USD still authors each
transform because Fabric's frame view does not propagate root writes into
referenced geometry. A 16-row split RTX edit-to-image probe (64×64, RGB,
depth and visual IDs) measured 28.22 → 17.92 ms on rerun (previously
28.36 → 19.37 ms). Its sampled center depth was identical before/after;
the masked mounted-camera test separately verifies
that edits reach the expected pixels. The split writer caches up to 262,144 USD
op pairs (enough for 4,096 rows × 64 links, approximately 120 MB at the ceiling).
Entries are created on demand. USD object-change notices invalidate external
op-order edits and re-composed prims; tests compare root and child world transforms.
The upstream-only USD view candidate is independent of this repository.

With a planning-only `JointLimits.planning_velocity` of 2 m/s, Newton built
without a physical cap and the hosted cuRobo 0.9 planner returned valid
38-point trajectories for both rows (19.77 ms warmed end-to-end median).
If both kinds of limit are present, planning uses the smaller; a Newton
physical cap still refuses at freeze. The simulator IR is unchanged by
building the planner-specific URDF.

### Memory

One fresh process per cell, same arm plus fixed floor and falling box, no
camera unless noted. Inside a 24 GB cgroup with a process-GPU guard; peak host
RSS from `/usr/bin/time -v` and sampled process GPU memory from
`nvidia-smi --query-compute-apps` (not whole-GPU use or torch-only allocations).
RSS is KiB and GPU memory MiB; before/after use the stock backend configuration.

| Backend | Envs | Peak RSS before / after (KiB) | Peak GPU before / after (MiB) |
|---|---:|---:|---:|
| Kit / PhysX | 64 | 8,414,600 / 8,349,816 | 5,714 / 5,554 |
| Kit / PhysX | 256 | 8,387,604 / 8,393,900 | 5,714 / 5,714 |
| Kit / PhysX | 1,024 | 8,809,268 / 8,805,244 | 5,940 / 5,940 |
| Newton / MJWarp | 64 | 1,812,824 / 1,682,368 | 294 / 294 |
| Newton / MJWarp | 256 | 1,676,240 / 1,686,108 | 320 / 320 |
| Newton / MJWarp | 1,024 | 1,745,332 / 1,724,984 | 480 / 480 |

After-change incremental peak RSS / GPU bytes per added environment were
approximately **235,115 / 873,813** (Kit 64→256), **548,459 / 308,565** (Kit
256→1,024), **19,947 / 141,995** (Newton 64→256), **51,835 / 218,453** (Newton
256→1,024). These are finite differences rather than per-env costs independent
of allocator size classes; in particular before-change RSS at 64 rows was noisy.
A single 64×64 camera per row (RGB, depth, visual ID) raised the 64-row peaks to
8,713,908 KiB / 5,807 MiB (Kit) and 2,017,964 KiB / 350 MiB (Newton). Torch memory
at first draw was only ~2.8 / 11.8 MiB respectively; that counter does not
measure render products, USD, PhysX pinned streams, or Warp solver buffers.

For split RTX, the process ran local Kit rendering with reference physics,
five visual transforms per row, one full-batch pose upload, then one masked
16×16 RGB/depth/ID draw. This measures stage/cache scale, not a full camera atlas.
These runs used the earlier 8,192-entry cap; the final lazy cap keeps all 10,240
entries in the 2,048-row case.

| Envs | Peak RSS before / after (KiB) | Peak GPU before / after (MiB) | Cached pairs after |
|---:|---:|---:|---:|
| 1,024 | 8,582,068 / 8,616,760 | 5,913 / 5,753 | 5,120 / 5,120 |
| 2,048 | 8,855,340 / 8,818,484 | 5,782 / 6,198 | 8,192 / 10,240 |

The capped cache does not drive the process peak; the opposite-signed RSS
changes in the two runs were each under 0.5%. At 2,048 rows 2,048 op pairs were
resolved on demand rather than retained.

An ablation of the public PhysX capacities lowered 64-row memory to
7,393,348 KiB / 3,750 MiB. The same deliberately aggressive capacities lowered
256 rows to 7,458,520 KiB / 3,846 MiB but **failed**: PhysX explicitly warned
that its 65,536-entry found/lost pair table could drop interactions and needed
at least 131,072 entries. Do not use that configuration at 256 rows. The
[`examples/memory_probe.py`](examples/memory_probe.py) profile keeps additional
pair capacity headroom: 7,488,404 KiB / 3,862 MiB at 256 rows, with no
capacity warning in the short probe. These are **not** library defaults: too-small contact
or pair buffers can drop contacts in denser worlds. Recheck pile/contact behavior and native logs
for each workload. Isaac Lab 3.0 reserves pinned host memory for contact/patch
streams and the collision stack, GPU global memory for found/lost pairs and
aggregate tables, and both for its heap. The adapter's full USD environment copy
retains clone-local camera, sensor and physics prims. Marking entire environments
instanceable would make descendants non-editable; USD geometry instancing needs
a separate parity test and does not eliminate physical state duplication.
Newton reads the prototype to build a replicated solver model; unchanged stock
GPU slopes are consistent with that native model and allocation, rather than
with the Python state-copy optimizations. No engine buffers or caches were
manually resized or cleared.

Reproduce the memory cases in a configured backend environment, one Kit process
at a time. Sample the process on the selected physical GPU through the entire
run rather than comparing device totals in a shared server. Example:

```sh
systemd-run --user --scope -p MemoryMax=24000000000 -p MemorySwapMax=0 \
  /usr/bin/time -v python "$pkg/examples/memory_probe.py" isaaclab 256
# For split-renderer stage/cache scaling, use: isaaclab 2048 --split-rtx
# In another terminal, monitor the process and enforce the device budget:
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv -lms 350
```
