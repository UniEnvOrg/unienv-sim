# Phase 2 control validation

`EEFPoseController` was exercised on a kinematic reference backend. These
results check the controller and asset kinematics, not tracking in a physical
simulator at a given control rate. PyRoki uses a geometry-free URDF of the target
chains, autodiff and batched projected, damped least squares; the optional
NumPy fallback uses canonical FK and finite differences.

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
| Marvin + Wuji / both wrists | 1.08 | 0.844 | Local asset only |
| Marvin + Wuji / three left fingertips | 0.886 | 2.66 | Circle and line only; see sweep miss below |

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
| Marvin + Wuji, both wrists | 183.31 | 313 |
| Marvin + Wuji, three fingertips | 239.46 | 352 |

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

## Solve throughput and warm start

Mean ms per **batch** for 48 FR3 circle targets of radius 65 mm, all rows
tracking the same path. Cold uses the fixed reset q for every sample; warm
uses the previous solution as q (the reference integrator reaches this q
in one step). Timings synchronize results and include the solve API's array
conversion and GPU transfers but exclude environment steps, model setup,
and first-call JIT. CPU: Xeon Gold 6154; GPU: RTX PRO 6000 Blackwell Max-Q.
These are shared-machine measurements, not latency guarantees.

| Envs | PyRoki CPU cold → warm (ms) | PyRoki GPU cold → warm (ms) | NumPy CPU cold → warm (ms) |
| ---: | ---: | ---: | ---: |
| 1 | 3.60 → 0.90 | 3.11 → 1.34 | 22.90 → 17.95 |
| 64 | 15.58 → 9.44 | 2.98 → 1.70 | 38.89 → 31.25 |
| 1024 | 115.86 → 77.25 | 2.63 → 2.12 | 202.52 → 148.08 |
| 4096 | 383.92 → 296.00 | 4.39 → 3.95 | 1160.72 → 846.83 |

Per-batch-shape first calls ran 3.4–4.8 s on CPU and 18.1–44.7 s on CUDA.
The portable API currently stages arrays through host memory on GPU worlds.

Reproduce from the repository root with the `mjcf` and `ik` extras and a
Menagerie checkout at `~/.cache/unienv_sim/corpus/mujoco_menagerie`:

```sh
export PYTHONPATH="$PWD/packages/unienv-sim/src"
JAX_PLATFORMS=cpu python -m pytest packages/unienv-sim/tests
JAX_PLATFORMS=cpu python -m pytest packages/unienv-sim/tests -m slow
OPENBLAS_NUM_THREADS=1 JAX_PLATFORMS=cpu python packages/unienv-sim/benchmarks/controllers.py
OPENBLAS_NUM_THREADS=1 JAX_PLATFORMS=cpu python packages/unienv-sim/benchmarks/controllers.py --solver numpy
CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false JAX_PLATFORMS=cuda \
  python packages/unienv-sim/benchmarks/controllers.py
```

## Verification environment

The commands used the interpreter with the planner dependencies installed.
The core package was loaded via `PYTHONPATH` without changing its editable install.
`pip install pyroki` found no PyPI distribution, so PyRoki was installed from
upstream at `388e43e1fc0d0ee382968d3dd72970fd62a0450c`. Pip's installed set was:

```text
pyroki 0.0.0 (Git commit above), jaxls 0.0.0 (Git 50a58be88c5ef74532f09e3f55268b4f02c490e3)
GitPython 3.2.1, colorlog 6.12.0, docstring-parser 0.18.0, embreex 4.4.0.post1,
gitdb 4.0.12, httpcore 1.0.9, httpx 0.29.0, jax_dataclasses 1.6.3,
jaxlie 1.5.0, jaxtyping 0.3.11, loguru 0.8.0, lxml 6.2.1, manifold3d 3.5.5,
mapbox_earcut 2.1.0, nodeenv 1.12.0, plyfile 1.1.5, pyliblzfse 0.4.1,
rich 15.0.0, robot_descriptions 3.4.0, shapely 2.2.0, six 1.17.0,
smmap 5.0.3, svg.path 7.1, termcolor 3.4.0, typeguard 4.7.0, tyro 1.0.17,
vhacdx 0.1.1, viser 0.2.23, wadler_lindig 0.1.8, yourdfpy 0.0.60
```

Pip replaced `rich` 14.3.4 and `viser` 1.1.1 in that shared environment.
Tests used `UNIENV_SIM_DISABLE=genesis` because the sibling Genesis worktree's
editable plugin spec expected a newer `RenderCapabilities` API. No external
backend was modified or tested for native IK. The existing JAX 0.12.0.1 and
MuJoCo 4.0.1 installs were reused.

For batched reference-policy throughput rather than tracking accuracy, see
[Reference Policy Benchmarks](reference-policy-benchmarks.md).
