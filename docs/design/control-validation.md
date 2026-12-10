# Phase 2 control validation

The tracking results below predate the mink/PyRoki dispatcher and the home retry.
They validate the controller and asset kinematics separately from the physics
servo response. The current [solve-only benchmark](#portable-ik-solve-throughput)
is reported separately.

## Tracking

Two environments, 36 samples per path, one reference step per sample. PyRoki
on CPU unless noted. The circle used radius 25 mm, the line moved +25 mm in x
and −25 mm in z, and the orientation sweep rotated by 0.30 rad about base y
with position fixed. The FR3 starts away from limits; the other scenes start
near the asset's first keyframe. FR3 errors reported per path:

| Path | RMS position (µm) | Max position (µm) | RMS angle (µrad) | Max angle (µrad) |
| --- | ---: | ---: | ---: | ---: |
| Circle | 0.147 | 0.292 | 0.282 | 0.556 |
| Line | 0.139 | 0.252 | 0.271 | 0.481 |
| Orientation sweep | 0.146 | 0.292 | 0.263 | 0.447 |

Both PyRoki and NumPy passed the FR3 conformance test (0.2 mm / 1 mrad).
The other assets, loaded with `Asset.load`, had these maximum observed errors
across the three paths (simultaneous targets for all listed links):

| Asset / TCPs | Max position (µm) | Max angle (µrad) | Note |
| --- | ---: | ---: | --- |
| Panda / hand | 0.369 | 0.554 | Rigid-tree check without the gripper tendon |
| UR5e / attachment | 0.289 | 0.490 | |
| UR10e / attachment | 0.432 | 0.601 | |
| Kinova Gen3 / pinch site | 0.345 | 0.853 | Includes continuous joints |
| xArm7 / TCP | 0.329 | 0.598 | Rigid-tree check without gripper loop closures |
| Unitree Z1 / `link06` | 0.857 | 1.67 | |
| ALOHA / both grippers | 0.649 | 2.85 | See gripper check below |
| Unitree G1 / both wrists | 0.910 | 0.420 | Floating base; 5 mm circle / line |
| Marvin CCS 696 + legacy Wuji / both wrists | 1.08 | 0.844 | Local asset only |
| Marvin CCS 696 + legacy Wuji / three left fingertips | 0.886 | 2.66 | Circle and line only; see sweep miss below |

The reference backend rejects the unmodified Panda and xArm7 because it does
not implement tendons or loop closures, respectively. The reported checks omit
only those constraints, downstream of the selected TCPs. On ALOHA a 25 mm
left and 110 mm right gripper command produced 25 mm and the actuator limit
of 37 mm; the reference backend now moves the passive side of the equality
when the sole position servo is on the follower.

Larger motions are not guaranteed from those same starts. G1 missed the 25 mm
circle/line by up to 10.3/16.8 mm; its orientation sweep still tracked. The
three Wuji fingertips missed the 0.30 rad sweep by up to 7.79 mm and 9.22 mrad
(1.17 mm and 1.34 mrad for a 0.10 rad sweep). This is a local bounded IK result,
not a proof of how much of the workspace is feasible. The Marvin/Wuji source
was read locally and is not included in the repository.

## MuJoCo CPU tracking with PD, gravity and contacts

The same FR3 paths ran with the asset's authored PD gains, 2 ms physics steps
and 20 ms control steps. Each scene included a falling box and a floor; both
environments had four contact points at the end of every run. The arm TCP
tracked in free space rather than making contact with the box. The 1-tick
column streams a 36-point trajectory at 50 Hz; others hold each target longer.
Each cell gives **maximum mm / mrad** measured from simulation state, not
error at the instantaneous IK solution.

| FR3 path | 1 tick | 10 ticks | 25 ticks |
| --- | ---: | ---: | ---: |
| Circle | 17.67 / 11.09 | 5.30 / 10.79 | 5.22 / 10.84 |
| Line | 2.77 / 10.68 | 4.90 / 10.78 | 5.03 / 10.67 |
| Orientation sweep | 4.89 / 26.45 | 4.84 / 9.30 | 4.79 / 10.52 |

Longer settling reduces circle lag but does not remove the roughly 5 mm
residual with the authored gains and uncompensated gravity. No gain tuning,
gravity compensation, or arm/obstacle contact controller was added.

A broader MuJoCo sweep used 18 targets per path and 10 ticks per target,
with the same floor/box and default gravity. Unlike the in-memory probe,
MuJoCo ran the unmodified Panda and xArm7 assets with their tendon and loop
constraints. These are descriptive maxima, not suite pass thresholds:

| Asset / TCPs | Maximum position (mm) | Maximum angle (mrad) |
| --- | ---: | ---: |
| Panda | 7.57 | 15.0 |
| UR5e | 11.70 | 21.1 |
| UR10e | 12.37 | 39.3 |
| Kinova Gen3 | 3.51 | 10.2 |
| xArm7 | 13.46 | 29.1 |
| Unitree Z1 | 72.32 | 906 |
| ALOHA, both arms | 19.57 | 65.5 |
| Unitree G1, both wrists | 1.57 | 10.0 |
| Marvin CCS 696 + legacy Wuji, both wrists | 183.31 | 313 |
| Marvin CCS 696 + legacy Wuji, three fingertips | 239.46 | 352 |

Z1's line and rotation sweep were within 1.73 mm / 5.24 mrad, but its
circle required large joint excursions and the simulated joints lagged their
targets. At each circle sample end, commanded-pose residual stayed at about
1 µm / 1 µrad or less. A 0.5 ms physics step reduced the circle miss to
11.56 mm / 230 mrad in a diagnostic run, but did not eliminate it.

On the first pass the G1 and Marvin links intersected the plane at reset.
The table uses their elevated starts (0.80 m and 1.20 m, respectively) and
G1's 5 mm circle/line. It checks wrist tracking with a stationary base, not
locomotion. Marvin/Wuji remained a dynamic failure after removing the ground
intersection: even a fixed home-pose hold with contacts disabled drifted by
about 180 mm with sub-micron commanded-pose error. The benchmark did not tune
its authored drives or diagnose their saturation further.

Run the installed backend kit (which also probes the portable warm-start
round-trip through MuJoCo) and reproduce the dynamic FR3 report:

```sh
export PYTHONPATH="$PWD/packages/unienv-sim/src:$PWD/packages/unienv-sim-mujoco/src"
MUJOCO_GL=egl JAX_PLATFORMS=cpu python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance \
  --backend reference,mujoco --report backend-report.json
JAX_PLATFORMS=cpu python packages/unienv-sim/benchmarks/controllers.py \
  --tracking-backend mujoco --settle-steps 1 10 25
```

## Portable IK solve throughput

FR3 Menagerie `attachment_site`: 48 poses along a 65 mm circle, the same
trajectory in each row. Mean milliseconds **per batch** after the first call;
fixed seed resets to the same FR3 joint configuration for each target, previous
seed uses the previous target's solution. The tables include host array
conversions and GPU transfers but exclude model setup, FK for benchmark
reporting, and physics. CPU: Xeon Gold 6154, one BLAS thread; GPU: RTX 3080.
MuJoCo 4.1.0, mink 1.4.0 (DAQP), JAX 0.12.1, pinned PyRoki, and jaxls at
`50a58be88c5ef74532f09e3f55268b4f02c490e3`. Baseline: NumPy DLS from `8cdb2956`,
run on the same FR3 and trajectory.

| Solver / device | Envs | First call (ms) | Fixed → previous seed (ms) | Max position / angle (µm / µrad) |
| --- | ---: | ---: | ---: | ---: |
| Old NumPy DLS / CPU | 1 | 5.6 | 14.23 → 11.37 | 0.34 / 0.41 |
| mink / CPU | 1 | 634 | 2.26 → 1.83 | 0.31 / 0.35 |
| Old NumPy DLS / CPU | 64 | 9.2 | 19.77 → 14.32 | 0.34 / 0.41 |
| PyRoki / CPU | 64 | 4,937 | 15.45 → 15.12 | 0.31 / 0.52 |
| PyRoki / CUDA | 64 | 7,168 | 7.09 → 6.95 | 0.31 / 0.52 |
| Old NumPy DLS / CPU | 1024 | 20.6 | 52.85 → 43.30 | 0.34 / 0.41 |
| PyRoki / CPU | 1024 | 3,582 | 215.27 → 199.19 | 0.36 / 0.45 |
| PyRoki / CUDA | 1024 | 4,402 | 9.38 → 9.37 | 0.31 / 0.52 |

Max errors cover both seed modes. The first mink call includes cold native QP
initialization and no JIT. PyRoki's first call compiles for that batch shape;
new packed mask or retry sizes can incur compilation too. CUDA materially
improved batched throughput, whereas constrained PyRoki on CPU was slower than
the old solver at 1024 rows. These are shared-machine measurements, not latency
guarantees.

Run the benchmark from the checkout root with `unienv-sim[ik]`, a Menagerie
checkout at `~/.cache/unienv_sim/corpus/mujoco_menagerie`, and JAX CUDA installed
for the second command. Select only a free CUDA device.

```sh
OPENBLAS_NUM_THREADS=1 JAX_PLATFORMS=cpu python packages/unienv-sim/benchmarks/controllers.py
OPENBLAS_NUM_THREADS=1 XLA_PYTHON_CLIENT_PREALLOCATE=false JAX_PLATFORMS=cuda \
  python packages/unienv-sim/benchmarks/controllers.py --batches 64 1024
```

### CPU batches: sequential mink versus PyRoki

The same FR3 benchmark also compares calling mink's QP sequentially for every
row to a vmapped PyRoki solve, on CPU. Mean ms per batch (fixed → previous
seed), excluding the first call:

| Envs | Sequential mink | PyRoki CPU |
| ---: | ---: | ---: |
| 2 | 2.80 → 2.30 | 3.27 → 4.90 |
| 4 | 4.03 → 3.17 | 4.96 → 4.42 |
| 8 | 6.46 → 4.63 | 5.82 → 5.01 |
| 16 | 11.49 → 7.69 | 6.55 → 6.48 |
| 64 | 41.00 → 28.12 | 13.90 → 15.16 |
| 1024 | 671.95 → 394.82 | 206.39 → 195.64 |

Mink avoided PyRoki's 3.1–3.6 s first call per shape and was faster for tiny
batches. PyRoki was faster for sustained larger batches. Both stayed below
0.36 µm / 0.52 µrad maximum pose error. Reproduce with the CPU command above,
adding `--solver mink --batches 2 4 8 16 64 1024` and then repeating with
`--solver pyroki`.

### Wound-up FR3 wrist at its lower limit

Start at the Menagerie `home` configuration with only joint 7 changed to its
lower bound (−3.0508 rad). Target the FK pose with other joints still at home
and joint 7 at +2.0 rad. The shortest rotation from the wound-up seed pushes
against its lower stop. These are **IK solution** residuals before any command
rate cap, not errors from a timed physics rollout. This isolates the same
limit mechanism as the archived P3 pregrasp, without replaying the grasp.

| Solver | Current seed only (m / rad) | With home retry (m / rad) |
| --- | ---: | ---: |
| Old NumPy DLS | 0.0455 / 0.227 | — |
| mink | 0.0455 / 0.227 | 1.65e−7 / 2.18e−7 |
| PyRoki | 0.104 / 1.009 | 1.00e−7 / 6.96e−8 |
| Genesis native, CPU | 5.54e−5 / 1.232 | 1.12e−7 / 8.14e−8 |

All current-only results stayed at the wrist stop; all three retries reached
joint 7 ≈ +2.0 rad. The controller slews commands when the home-seeded solution
wins; the instantaneous feasible IK solution is not sent as a jump to the drive.
Genesis's default remains portable; the native row was explicitly opted in.

For batched reference-policy throughput rather than tracking accuracy, see
[Reference Policy Benchmarks](reference-policy-benchmarks.md).
