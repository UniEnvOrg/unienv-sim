# Historical Isaac Lab 3 performance measurements

These are December 2026 snapshots, not current conformance status or hardware
requirements. For current checks and reproducible commands, see
[VALIDATION.md](VALIDATION.md).

The benchmarks and Menagerie loads below were measured at the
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
| Newton + Warp | Cold | 2.02 | 65.89 | 96.13 |
| Newton + Warp | Warm | 1.93 | 5.66 | 6.94 |
Run `python packages/unienv-sim-isaaclab/examples/probe_runtime.py` in a Newton environment.

## Menagerie robots

MuJoCo Menagerie `526cc497b73413ecd990200b926be9357c6e6b26`; four clones,
`Asset.load` → USD export → build → 24 physics steps → reset rows 1 and 2.
Reset rows matched initial states (absolute tolerance 2e-5) and the other
rows were bitwise unchanged. No actuator policies or visual fidelity assertions
were used in this test.

| Model | Joints / links | Newton / Warp |
|---|---:|---|
| Franka FR3 | 7 / 10 | Pass |
| Franka Panda, hand removed (upstream `panda_nohand.xml`) | 7 / 10 | Pass |
| Franka Panda with hand | 9 / 12 | Pass |
| Universal Robots UR5e | 6 / 8 | Pass |
| Universal Robots UR10e | 6 / 8 | Pass |
| Unitree Go2, floating root | 12 / 13 | Pass |
| Robotiq 2F-85 | 8 / 15 | Pass |
| Robotiq 2F-85 v4 | 6 / 12 | Pass |

```sh
git clone https://github.com/google-deepmind/mujoco_menagerie.git build/menagerie
repo=$PWD/build/menagerie
git -C "$repo" checkout --detach 526cc497b73413ecd990200b926be9357c6e6b26
# The core importer with MuJoCo 3.12 sees bare mesh paths after parsing these
# MJCFs, not the original compiler meshdir. Add aliases in this test clone.
for model in franka_fr3 franka_emika_panda robotiq_2f85 robotiq_2f85_v4; do
    (cd "$repo/$model" && for mesh in assets/*; do ln -s "$mesh" "${mesh##*/}"; done)
done
for backend in isaaclab-newton; do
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

| Envs | Newton env-steps/s | MiB |
|---:|---:|---:|
| 1 | 4,198 | 750 |
| 64 | 259,903 | 750 |
| 1,024 | 3,412,541 | 910 |
| 4,096 | 12,257,787 | 1,486 |

Render measures RGB only, one camera per env, including one physics step per
batch, 10 warm-up batches and 25 timed batches.
The conformance run shared GPU 0 during these timings; they are useful for
ordering and scale, not isolated peak rates.
None of the measurements include segmentation conversion. `images/s = batch fps × envs`.

| Envs | Resolution | Newton / Warp fps | MiB |
|---:|---:|---:|---:|
| 1 | 64×64 | 244.62 | 1,294 |
| 16 | 64×64 | 244.51 | 1,300 |
| 64 | 128×96 | 197.88 | 1,412 |
| 16 | 320×240 | 268.89 | 1,476 |

## Bounded performance pass

After review fixes the Newton suite passed 106 tests (62 skipped) and
cleared the nightly drift gate with no
unbaselined metrics. The core had 330 passes, six skips and ten deselections;
strict MkDocs build passed with the shared theme. Full-suite peak RSS / sampled
GPU memory were 2,701,716 KiB / 412 MiB for Newton.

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
pixels and depth changing correctly as geometry moved.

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
| Newton / MJWarp | 64 | 1,812,824 / 1,682,368 | 294 / 294 |
| Newton / MJWarp | 256 | 1,676,240 / 1,686,108 | 320 / 320 |
| Newton / MJWarp | 1,024 | 1,745,332 / 1,724,984 | 480 / 480 |

After-change incremental peak RSS / GPU bytes per added environment were
**19,947 / 141,995** (Newton 64→256) and **51,835 / 218,453** (Newton
256→1,024).
