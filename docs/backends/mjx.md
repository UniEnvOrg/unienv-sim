# MJX

For native settings, see the generated [MJX](native-options/mjx.md) option reference.

`unienv-sim-mjx` runs [MuJoCo MJX](https://mujoco.readthedocs.io/en/stable/mjx.html)
with **JAX by default**, or **MJX-Warp** by explicit opt-in
(`options={"adapter": {"impl": "warp"}}`). It is a physics-only adapter: pair
it with a renderer when you need cameras. It shares the MuJoCo family's
MjSpec scene composition and MJCF asset inputs.

```bash
pip install -e packages/unienv-sim -e packages/unienv-sim-mujoco -e 'packages/unienv-sim-mjx[sim]'
```

Install the JAX build for your target device separately. The validated NVIDIA
stack uses matching MuJoCo and MJX major.minor versions (`>=4.1.0,<4.3`),
Python 3.12 and CUDA 13, and supports JAX 0.12.1–0.12.2. JAX 0.12.2 changes
float32 GPU results slightly: in a 0.6 s box drop, the maximum position error
relative to CPU MuJoCo was 4.55 µm on 0.12.2 versus 3.92 µm on 0.12.1.
On machines with different GPU architectures, expose only the GPU being used:
`CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false`. Use the current
UniEnvPy checkout for masked functional adapters. The package can be discovered
without importing the simulator or JAX. The Warp option additionally needs the
MJX Warp runtime and CUDA. The [upstream install guide](https://mujoco.readthedocs.io/en/4.1.0/mjx.html#installation)
describes the `mujoco-mjx[warp]` extra. It pins Warp 1.19.0 with 4.1.0
and Warp 1.20.0 with 4.2.0. This option executes
`mjx.step` on Warp-backed JAX arrays, not the standalone MJWarp adapter, and
cannot be differentiated. Set `naconmax` (whole batch) and `njmax` (per row)
when the default capacities (128 × batch size and 512 respectively) are not
appropriate. A build cannot fall back silently from Warp to JAX.

**GPU memory default.** When the MJX runtime loads, it sets
`XLA_PYTHON_CLIENT_PREALLOCATE=false` unless an `XLA_PYTHON_CLIENT_*` setting or
`XLA_CLIENT_MEM_FRACTION` is already set. JAX reads it when it creates the GPU
client, so importing JAX first is fine. The default is process-wide and is
inherited by child processes. If the GPU client already exists, MJX warns once:
the new setting cannot change that client. Set `XLA_PYTHON_CLIENT_PREALLOCATE`
to `false` before the first JAX GPU operation to prevent preallocation, or to
`true` before starting Python to restore JAX's preallocation.


<!-- generated sharp bits -->

## Stateful and functional paths

```python
--8<-- "examples/first_scene_mjx.py"
```

Output:

```text
Stateful joint positions: (3, 2)
Jitted trajectory: (32, 3, 2)
Masked reset retained unselected rows: True
```

Use the regular `make_env` and generic nodes for stateful tasks, including portable
IK. The underlying `world.func_world` and its built initial state are available
after the first build. Use explicit state passing, `jax.jit` and `jax.lax.scan`
for device-side rollouts. Functional versions cover joint state, root pose,
link/site pose, and actuator targets (including normalized/delta actions).
`FuncContact` and `FuncBodyProperties` cover the two MJX components without a
stateful wrapper. Camera, task and high-level IK nodes are not functional MJX
nodes. Reverse-mode autodiff is subject to upstream MJX limitations: the
multi-iteration constraint solver uses a dynamic loop; a one-iteration step is
differentiable in the tested arm case. Contact changes are nonsmooth.

## Physics and resets

- Generalized joint coordinates, world-frame root poses/twists, body poses, and
  per-actuator position, velocity and effort targets use the canonical schema.
  Fixed roots can be moved independently of other envs without giving them
  a dynamic root joint. On JAX, `native_state(mask=...)` and
  `write_native_state(packet, mask=...)` support full-batch and row-local branching
  on the same scene and backend. Warp exposes portable snapshots; its batch-global
  last-solve buffers are not part of its native integration packet.
- **Passive springs:** Both implementations retain native linear joint springs.
  MJX-JAX refuses nonlinear joint stiffness at build time, even on verbatim
  MJCF, because its passive solver ignores the higher-order coefficients.
  Use `impl="warp"` or MuJoCo to retain those coefficients.
- **Masks:** stateful calls pack selected rows; functional calls accept and return
  full-batch arrays. A functional reset restores the built initial motion and
  retains current model properties; a functional reload also restores the model
  parameters. A compatible `template=` supplies custom initial conditions or
  properties within `jit`. On the stateful path, the core samples `SceneSpec`
  distributions at their authored `resample_on` phase. No native RNG is seeded;
  reproducibility is per-process, not bitwise across devices.
- **Slots:** `reload` only. A full reload can switch the single choice used by
  the batch. Masked reload resamples within the existing topology; it never
  changes the choice. This is an adapter limitation: installed MJX 4.1.0
  can filter dynamic contacts using a vmapped `geom_margin` in both implementations.
  Geometry sizes and types cannot differ by row. Positive,
  uniform object scale is supported at build, preserving density.
- **Dry friction:** `Joint.friction_hold=True` stiffens positive joint friction without raising its
  breakaway effort. MJX-JAX float32 can still creep under gravity (up to 0.106 rad over 10 s for
  the SimReady cube). Use `JAX_ENABLE_X64=true` for longer holds (0.0034 rad in the same test).
- **Per-env properties:** `Contact` provides per-body net force (NaN until after
  a physics step); `BodyProperties` supports mass with inertia scaling, sliding
  friction, and the MuJoCo-family [direct restitution mapping](mujoco.md#restitution-across-mujoco-family-solvers).
  Friction and restitution on explicit contact pairs cannot be overridden
  through these body operations. Warp `Contact` reads native world-frame
  `<contact reduce="netforce">` sensors. Create the `Contact` component before
  the first build; for `FuncContact`, call `declare_contact(world, entity, bodies=None)`
  from `unienv_sim_mjx.components` before compilation. Pass the same `partner=(entity, bodies)`
  to both `declare_contact` and `FuncContact` when filtering on Warp. On JAX, `FuncContact` builds a
  geom mask over solved contact arrays and needs no declaration. Only requested bodies
  get sensors. `contact_sensor_maxmatch` is sized from the solver capacities.
  As in stock MJX, size the global `naconmax` and per-world `njmax` adapter
  options for your workload. Forces are returned as reported by upstream,
  including partial force if capacity is exhausted. In MJX 4.1.0, the
  [public `Data` API](https://mujoco.readthedocs.io/en/4.1.0/mjx.html) does not
  expose the Warp contact or constraint occupancy; even debug mode does not
  check capacity. Warp refreshes the inverse weights via
  MuJoCo's public `mj_setConst` on the host only for edited rows, using one model
  and scratch data per update. Full-batch edits still scale with the number of
  selected rows; these edits are not differentiable and are not part of a tick.
- **Restitution by cone (MJX 4.1.0):** the realistic-inertia matrix comprises 72
  impacts per cone (sphere, box, tilted box and edge; 1, 2 and 4 ms; six values
  of `e` between .1 and .99). With the elliptic cone, Warp and both JAX
  precisions matched CPU MuJoCo within .05 in all 72. With the default
  pyramidal cone at sliding friction .05, both Warp routes stayed within .003;
  JAX float32 missed .05 in 9 of 72 (worst .217), and JAX float64 matched within
  .05 throughout. Set `JAX_ENABLE_X64=true` before startup for double precision.
  Warp emits a build-time warning for the [low mixed-friction heuristic](mujoco.md#restitution-across-mujoco-family-solvers)
  on the pyramidal Newton solver, with or without restitution. Remedies are
  elliptic, CG, or tuning `impratio` (lowering it reduces pyramidal row weights).
  `options={"adapter": {"impl": "warp", "debug_checks": True}}` opts in to
  checking public `qpos` and `qvel` on canonical state observation. An eager
  read raises `UnienvSimError`; a failed jitted read surfaces the same message
  in JAX's callback error. By default those reads and syncs are not added.
  Supported [per-environment asset override paths](../guides/asset-overrides.md#distributions-in-overrides)
  match the shared MuJoCo declarations. The controller's authored velocity
  bounds are distinct from a runtime per-environment velocity-limit override,
  which this backend does not declare.
- **Options:** `timestep`, `substeps`, `integrator`, `solver`, `iterations`,
  `ls_iterations`, `cone`, `impratio`, `compilation_cache_dir`, under
  `PhysicsSpec.backends["mjx"]["adapter"]`. The control
  period must be a multiple of the physics step times substeps. Native feature
  support depends on implementation. Warp supports zero-DoF worlds and
  cylinder/ellipsoid against box, mesh and hfield; JAX rejects those pairs in
  4.1.0. Hfield is not a portable IR collider.
- **Deformables:** rods, cloth and volumes use the native Warp flex solver, with
  separate canonical vertex position and velocity arrays. Masked reset retains
  the other rows, and rigid-body equality attachments follow sampled link poses.
- **Tactile:** the derived taxel grid is available on JAX, not on this adapter's
  Warp path. The reducer would need the separate batch-global contact layout.

Pure MJX exposes `FuncSensorNode` for precompiled native IMU, force/torque,
joint-effort and range channels, and `FuncActuatorTargetNode` with fixed-shape
staged commands for JIT/scan. The host still owns scene sampling, structural
reloads, higher-level IK, recording, and split rendering. See the separate
pure-JAX parity table in `packages/unienv-sim-mjx/VALIDATION.md`.

## Rendering and performance

Use `make_world(scene, physics="mjx", render="mjwarp", num_envs=64)` for CUDA
ray-traced cameras or `render="mujoco"` for MuJoCo's renderer. On the same CUDA
device the MJWarp adapter imports the JAX pose buffer using DLPack, then copies
into its renderer-owned buffers on device. MuJoCo needs pose data on the host.
Only due cameras sync, honoring `render_mask`; the physics loop need not render.

Upstream [MJX-Warp 4.1.0 batch rendering](https://mujoco.readthedocs.io/en/4.1.0/mjx.html#batch-rendering)
produces native RGB and metric optical depth on CUDA. It is not a UniEnv camera
route: 4.1.0 clips foreground and background geometry using the model-wide near
and far planes. Use the split MJWarp renderer for independent per-camera planes. See the [upstream
registry](#upstream-limitations) for the versioned evidence.

Call `configure_compilation_cache()` from `unienv_sim_mjx.cache`, or set
`JAX_COMPILATION_CACHE_DIR` before any JAX compilation. The helper defaults to
`~/.cache/unienv_sim/mjx-xla` (under `$XDG_CACHE_HOME` if set). Use a directory
only trusted users can write. Batch shapes and model topology affect cache keys.
For measured throughput, first-call compilation, render sync and drift, see
`packages/unienv-sim-mjx/VALIDATION.md` in the repository and the generated
[support matrix](support-matrix.md).

## MJX at room scale

Default JAX (MJX 4.1.0) is **limited at room scale**. In the 15-room
`2026-12-12.32` audit at N=1 and N=16, 11 rooms raised `UnsupportedError`
(`physics.mjx.model.unsupported`) during model conversion:

- Bedroom and living room, seeds 0–2: cylinder–box collision (6 rooms).
- Office, seeds 0–2: cylinder–mesh collision (3 rooms).
- Kitchen, seeds 1–2: convex mesh cooking produced no edge face normals (2 rooms).

The other four **built**, but timed out during the first step, with profiles
in JAX contact-group tracing. Limits include startup and build: 240 s on CPU,
360 s on CUDA. These are not measured step times or unsupported-model errors.

| Room | Device | Build s (N=1 / 16) | Peak process RSS MiB (N=1 / 16) |
| --- | --- | ---: | ---: |
| `dining_0` | CPU | 41.59 / 34.19 | 3108 / 10150 |
| `dining_1` | CPU | 19.73 / 24.37 | 3372 / 9566 |
| `dining_2` | CPU | 18.88 / 21.44 | 3579 / 10095 |
| `kitchen_0` | CUDA | 101.45 / 74.85 | 5600 / 8094 |

`kitchen_0` also peaked at 9126 / 73532 MiB on the GPU. For these rooms,
use MuJoCo if you need a tested stepping path; MJX does not switch engines
automatically.

Even a pair of articulated objects can hit the first-step limit. On CPU at
N=2, one loose `objects/simready/kitchenware_kettle_n01@0.1.0` passed a
20-step probe in 59 s end to end. Adding a fixed copy of the same kettle
left the first step unfinished at the 1,200 s process timeout (15 s to reach
the step). Profiles showed convex contact tracing followed by JAX compilation;
process RSS reached 68.16 GiB at 1,133 s. This was not a model refusal.
