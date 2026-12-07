# MJX

For native settings, see the generated [MJX](native-options/mjx.md) option reference.

`unienv-sim-mjx` runs [MuJoCo MJX](https://mujoco.readthedocs.io/en/stable/mjx.html)
with the **JAX implementation**, not MJX-Warp. It is a physics-only backend:
pair it with a renderer when you need cameras. It shares the MuJoCo family's
MjSpec scene composition and MJCF asset inputs.

```bash
pip install -e packages/unienv-sim -e packages/unienv-sim-mujoco -e 'packages/unienv-sim-mjx[sim]'
```

Install the JAX build for your target device separately. The validated NVIDIA
stack is MuJoCo and MJX 4.0.1, Python 3.12 and JAX 0.12.0.1 with CUDA 13. On
machines with different GPU architectures, expose only the GPU being used:
`CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false`. Use the current
UniEnvPy checkout for masked functional adapters. The package can be discovered
without importing the simulator or JAX.

**GPU memory default.** When MJX is the first to load JAX, it defaults to
`XLA_PYTHON_CLIENT_PREALLOCATE=false` so starting a simulator does not reserve
most of a shared GPU. It respects existing `XLA_PYTHON_CLIENT_*` settings and
`XLA_CLIENT_MEM_FRACTION`. Set `XLA_PYTHON_CLIENT_PREALLOCATE=true` before
starting Python to restore JAX's preallocation. If the application or another
library already imported JAX, MJX leaves it alone and warns once when the
default/preallocating allocator may reserve GPU memory. In that case set
`XLA_PYTHON_CLIENT_PREALLOCATE=false` before importing JAX.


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
  a dynamic root joint. `state(mask=..., include_native=True)` adds `_native.mjx`
  for same-live-build restore, including full and one-row branching.
- **Masks:** stateful calls pack selected rows; functional calls accept and return
  full-batch arrays. A functional reset restores the built initial motion and
  retains current model properties; a functional reload also restores the model
  parameters. A compatible `template=` supplies custom initial conditions or
  properties within `jit`. On the stateful path, the core samples `SceneSpec`
  distributions at their authored `resample_on` phase. No native RNG is seeded;
  reproducibility is per-process, not bitwise across devices.
- **Slots:** `reload` only. A full reload can switch the single choice used by
  the batch. Masked reload resamples within the existing topology; it never
  changes the choice. Geometry sizes and types cannot differ by row. Positive,
  uniform object scale is supported at build, preserving density.
- **Per-env properties:** `Contact` provides per-body net force (NaN until after
  a physics step); `BodyProperties` supports mass with inertia scaling, sliding
  friction and restitution via the MuJoCo damping ratio. Friction/restitution
  on explicit contact pairs cannot be overridden through these body operations.
  Supported [per-environment asset override paths](../guides/asset-overrides.md#distributions-in-overrides)
  match the shared MuJoCo declarations. The controller's authored velocity
  bounds are distinct from a runtime per-environment velocity-limit override,
  which this backend does not declare.
- **Options:** `timestep`, `substeps`, `integrator`, `solver`, `iterations`,
  `ls_iterations`, `cone`, `impratio`, `compilation_cache_dir`. The control
  period must be a multiple of the physics step times substeps. Native feature
  support (including supported collision pairs) is limited to MJX JAX;
  unsupported native features are rejected during model lowering. Flex,
  particles and park/native slot modes are not provided.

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

Call `configure_compilation_cache()` from `unienv_sim_mjx.cache`, or set
`JAX_COMPILATION_CACHE_DIR` before any JAX compilation. The helper defaults to
`~/.cache/unienv_sim/mjx-xla` (under `$XDG_CACHE_HOME` if set). Use a directory
only trusted users can write. Batch shapes and model topology affect cache keys.
For measured throughput, first-call compilation, render sync and drift, see
`packages/unienv-sim-mjx/VALIDATION.md` in the repository and the generated
[support matrix](support-matrix.md).
