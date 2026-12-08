# MJX validation

**Stack.** RTX PRO 6000 Blackwell Max-Q (GPU 0, driver 595.99.02), Xeon Gold
6154 host, Python 3.12.16, NumPy 2.3.5, MuJoCo / `mujoco-mjx` 4.0.1 and
JAX / jaxlib / CUDA 13 plugin 0.12.0.1. UniEnvPy editable `main` at `8750d09`.
Split rendering used MuJoCo classic GL via EGL and MuJoCo Warp 4.0.1 / Warp
1.19.0. Validation installed MJX in a local virtual environment layered on
`unienv-sim`; neither the shared conda environment nor UniEnvPy was modified.
For checkout tests put its `packages/*/src` directories first on `PYTHONPATH`
so older installed copies cannot shadow the checkout.
These timings are indicative: the machine was shared, measures are wall clock,
and JAX kernel and compiler caches depend on the exact runtime.

```bash
export CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false
python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend mjx --drift-anchor mujoco \
  --report /tmp/conformance-mjx.json
pytest packages/unienv-sim-mjx/tests
JAX_PLATFORMS=cpu pytest packages/unienv-sim-mjx/tests -k 'pure_rollout or reverse_mode'
python packages/unienv-sim-mjx/tools/menagerie.py "$MENAGERIE_DIR"
python packages/unienv-sim-mjx/tools/render_sync.py

# Separate processes: create an empty cache for the first run; reuse it for the second.
cache=$(mktemp -d)
python packages/unienv-sim-mjx/tools/benchmark.py --cache "$cache"
python packages/unienv-sim-mjx/tools/benchmark.py --cache "$cache"
python scripts/run_doc_examples.py --check
scripts/fetch_docs_theme.sh  # one-time setup if the shared theme is not present
mkdocs build --strict
```

## Historical CUDA contract run

**34 passed, 26 skipped, 0 failures** (22 passes carry the `mjx` tag; the rest
are shared checks including the two drift probes). The 26 skips are 23 render,
lighting or cross-renderer checks (MJX does not supply a renderer), two
park-mode cases, and one undeclared per-environment actuator velocity limit.
The current conformance snapshot and its device are listed under
[Stateful versus pure JAX parity](#stateful-versus-pure-jax-parity). The backend probes cover fixed-root collisions after a
masked teleport, floating/planar coordinate layout, solver freshness, seed
isolation, masked lifecycle, runtime properties and asset overrides, loop
and tendon constraints, portable end-effector control and L1 controller replay.

The CUDA package tests cover JIT/scan agreement with the
stateful path, masked native-leaf restoration, UniEnv's functional-node
adapter, analytic resting forces for pyramidal and elliptic cones, distinct
reload-slot layouts, reverse-mode sensitivity with a one-iteration solver,
and split render projection/depth/segmentation with mask placement. The rollout
and gradient tests also passed with `JAX_PLATFORMS=cpu`.

## Drift against CPU MuJoCo

Same initial L1 state and target sequence, 2 ms physics step and 20 ms control
period, MJX float32. Fixed roots match exactly in these probes.

| Kit scene | Signal | RMS | Max absolute |
| --- | --- | ---: | ---: |
| Two-link arm, 50 ticks | Joint position (rad) | 3.23e-8 | 1.49e-7 |
| Two-link arm, 50 ticks | Joint velocity (rad/s) | 4.83e-7 | 2.09e-6 |
| Box drop, 30 ticks | Root translation (m) | 3.30e-6 | 3.92e-6 |
| Box drop, 30 ticks | Root rotation (rad) | 6.50e-6 | 2.02e-5 |
| Box drop, 30 ticks | Root linear velocity (m/s) | 1.94e-5 | 5.81e-5 |
| Box drop, 30 ticks | Root angular velocity (rad/s) | 2.16e-4 | 8.02e-4 |

This is short-horizon drift on two scenes, not indistinguishable contact
trajectories for arbitrary models.

## Menagerie

Three published MJCF models from Menagerie `526cc49` passed `Asset.load` →
`SceneSpec` → MJX build → ten physics steps on four envs → masked reset.
Selected rows returned to their initial canonical state within 1e-6;
unselected rows matched their stepped snapshots exactly.

| Model | Canonical joint coordinates | Bodies | Configuration |
| --- | ---: | ---: | --- |
| `franka_fr3/fr3.xml` | 7 | 10 | Fixed base; upstream warns about coplanar collision-mesh faces |
| `universal_robots_ur5e/ur5e.xml` | 6 | 8 | Fixed base |
| `unitree_go2/go2_mjx.xml` | 12 | 13 | Floating base; authored MJX model, no ground in this lifecycle probe |

This is a smoke test, not a validated set of robot tasks. The MJX Go2 asset
has solver options of its own; when using the native file directly, MjSpec
reports that the composed scene's options win. A backend-specific MJCF source
can be supplied through `Asset.load` when a collision-heavy model needs tuning
for MJX.

## CUDA throughput and compilation

Two-link kit scene, 2 ms per physics step, 128 steps per run and median of
five synchronized runs. Both paths set the same position targets and compute
joint observations; only the final observation is returned. The stateful path
uses generic nodes and the `FuncWorldBasedWorld` adapter; the jitted path can
eliminate unused per-tick observation work. No rendering, logging or policy is
included. `First stateful step` includes first JIT execution, not model build
or later node dispatch. `Pure rollout JIT` times `lower().compile()` without
execution. The warm columns use a populated persistent cache in a fresh process.

| Envs | Stateful env-steps/s | Pure env-steps/s | First stateful step cold / warm (s) | Pure rollout JIT cold / warm (s) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 105 | 1,417 | 8.78 / 2.82 | 5.93 / 0.61 |
| 64 | 6,205 | 101,338 | 9.28 / 2.93 | 8.05 / 1.22 |
| 1,024 | 127,379 | 979,069 | 8.63 / 2.15 | 6.80 / 0.66 |
| 4,096 | 455,756 | 5,479,991 | 11.67 / 2.75 | 8.27 / 0.88 |

Model build/initial-state materialization took 3.69–5.97 s cold and
3.03–5.00 s warm. A persistent hit avoids backend compilation, not Python
import, model lowering, JAX tracing or executable deserialization. These
rates are for a small arm, not estimates for dense contact, larger robots,
or an end-to-end learning pipeline.

## Split rendering

One stepped box, one 64 × 48 depth camera, median of 30 synchronized calls.
The `sync` column measures the renderer call on a ready canonical snapshot;
pipeline time includes synchronization and rendering, not physics stepping.

| Pairing | Rendered rows | Pose sync (ms) | Depth pipeline (ms) | Pose transfer |
| --- | ---: | ---: | ---: | --- |
| MJX → MJWarp | 1 | 0.306 | 2.07 | CUDA DLPack, then device-local copy into render buffers |
| MJX → MJWarp | 64 | 0.319 | 1.78 | Same device path |
| MJX → MuJoCo GL | 1 | 0.035 | 0.67 | JAX device → host pose arrays |
| MJX → MuJoCo GL | 64 | 0.067 | 24.26 | Same host path; rendering per env |

`torch.Tensor.data_ptr()` matched the source JAX buffer's CUDA pointer for
MJWarp at both sizes. This verifies zero-copy import, not zero-copy mutation
of renderer storage. The projection tests also render one masked row from a
three-env batch; the camera observation is returned on the JAX device with
unrendered rows filled as specified. Rendering is not part of the pure JAX
rollout graph.

## Limits not claimed

- One static MJX collision/constraint layout per batch. No `native` or
  `park` slots, heterogeneous scales, or structural masked reload. Reload-mode
  choices change only in a full rebuild. Scale must be positive, uniform, and
  shared by the envs, following the MuJoCo-family composer.
- The supported override list is explicit. There is no per-row native
  `actuator.velocity_limit` clamp. Body friction/restitution are scalar contact
  coefficients, not edits to explicit contact pairs; `Contact` reports net
  forces, not a portable point list.
- No fluid/flex, native high-level IK integration or renderer. Native MJCF
  support is bounded by the pinned JAX implementation and its contact and
  model features. CUDA and representative CPU paths were tested; ROCm was not.
- Core scene sampling and topology creation are hosted Python operations.
  The functional mask changes leaves within a built topology; it does not draw
  from an implicit RNG. Reverse-mode support is limited by MJX's dynamic
  constraint-solver loop, and no cross-device determinism is promised.


## Stateful versus pure JAX parity

The [stateful conformance report](../../docs/backends/reports/mjx.json) is from
JAX CPU with `XLA_PYTHON_CLIENT_PREALLOCATE=false`: **70 passed, 57 skipped**,
including two report-only drift comparisons against MuJoCo. On the current
portable box-drop fixture, maximum translation error is 4.35 µm and maximum
rotation error is 24.83 µrad. Its real split CameraNode case pairs CPU MJX
with MuJoCo GL; rendering is not claimed for pure MJX.
The CUDA figures above are historical, not the hardware used for this run.
The CPU package suite passed 26 tests, including native option readback and
allocator import order, with the CUDA-only split test skipped. A separate RTX
3080 run passed all three selected cases: masked split projection through GL
and `mjwarp.raytrace`, and the staged-controller scan.
On the RTX 3080, `examples/first_scene_mjx.py` also completed after importing
`unienv_sim` and JAX first, with the preallocation setting initially unset.
The warm-cache run, including the jitted rollout and masked reset, used
258 MiB sampled peak device memory and 1.74 GiB peak host RSS. A separate
probe that initialized the GPU client first verified the one-time warning.

| Contract | Stateful adapter | Pure MJX (fixed compiled layout) |
| --- | --- | --- |
| Physics and row-local parameter edits | Host scene sampling and reset/reload; 15 independent override probes | `MjxState` contains immutable batched solver data, parameters and contact state; numeric update/reset templates fit `jit` and `scan` |
| Checkpoint / branch | `native_state()` with whole-batch or packed masked restore across processes; rebuild the same scene and backend | Retain compact immutable JAX integration and last-solve leaves; rederive workspace with `mjx.forward`, no host array copies |
| Control | Portable position, velocity and effort, generic controller stack | Joint-target nodes with fixed-shape staged commands and boolean row mask |
| Sensors | IMU, force/torque, joint torque, range; derived tactile | `FuncSensorNode` reads the four precompiled native sensor contracts under `jit`/`scan`; no portable functional sensor contribution or derived tactile node |
| Camera, hosting, recording | Split rendering and hosted facade; portable L0/L1 recording | These services, structural rebuilds, and distribution sampling stay on the host |

Full-batch shapes, static actuator indices and static native sensor channel
addresses are required throughout a trace. Rebind after a structural compile;
retain or supply a resolved reset/reload template for seeded variations. There
is no cross-device bitwise promise or general reverse-mode guarantee through
contact solves. `packages/unienv-sim-mjx/tests` exercises the functional cases.

## Packed I/O and explicit fused ticks

RTX 3080, `XLA_PYTHON_CLIENT_PREALLOCATE=false`, 64 toy-arm worlds: masked
one-row native restore fell from 147.27 to 4.65 ms; unmasked restore was 3.55
versus 3.16 ms. Reading four packed rows fell from 16.3 ms to 0.36 ms in the
repeated read probe. These are warm medians from the whole-tree I/O change. Masked gather/scatter
now share executables by power-of-two capacities; packing or trimming the
public, exact-length arrays still involves shape-specific adapter operations. `step_with_targets` was checked against separate
masked target/step/read calls and preserves the state on validation failure.

An opt-in persistent JAX cache reduced first-step wall time for the lightweight
arm in a fresh process from 7.60 to 2.70 s; initialization was 6.23 and 5.04 s.
The full FR3 collision model was not given a completed cold-compile/cache-hit
pair. The cache cannot help until a compatible executable has finished
compiling. MJX opts out of preallocation when no user memory setting is
present, even if JAX was imported before MJX. This applies to new GPU clients,
not to an allocator that JAX already initialized.

The explicit fused tick measured 2.42 ms against 3.34 ms for separate calls
with the same narrow observations (RTX 3080, one arm world, blocked results).
It does not implicitly bypass user nodes in `WorldEnv.step`.

Fresh-process physics-only memory, RTX 3080, toy arm, preallocation disabled;
peak host from `/usr/bin/time -v`, GPU sampled via NVML:

| Envs | Host GB before → after | GPU MiB before → after |
| ---: | ---: | ---: |
| 64 | 2.72 → 2.71 | 522 → 524 |
| 256 | 2.84 → 2.84 | 524 → 512 |
| 1024 | 2.85 → 2.87 | 514 → 524 |

Differences in sampled GPU process peak are within allocator noise; the fixed
compiler/device pool dominates this probe. Post-step resident host increment
between 64 and 1024 rows was about 142 → 159 kB per additional environment.
The earlier allocator-level audit with preallocation disabled saw about 7.6 kB
of live device bytes per additional row, which is not the driver-reserved peak.
