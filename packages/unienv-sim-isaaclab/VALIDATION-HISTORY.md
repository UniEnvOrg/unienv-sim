# Historical Isaac Lab 3 performance measurements

These are December 2026 snapshots, not current conformance status or hardware
requirements. For current checks and reproducible commands, see
[VALIDATION.md](VALIDATION.md). The Newton + Kit RTX hybrid was a diagnostic
probe and is not registered as a backend.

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
