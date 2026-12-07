# UniEnv Sim MJX

`unienv-sim-mjx` implements the UniEnv Sim physics role with **MuJoCo MJX**, with JAX by default.
It builds from `SceneSpec` using the shared MuJoCo MjSpec composer. The stateful
`SimWorld` facade uses UniEnvPy's `FuncWorldBasedWorld`; generic nodes, controllers,
recorders and camera routing use the same API as on the other backends. For
training without a Python loop, bind functional nodes to `world.func_world` and
thread the `MjxState` pytree through `jax.jit` and `jax.lax.scan`.

## Install

Python ≥3.11; MuJoCo / `mujoco-mjx` 4.0.1. From a checkout:

```sh
pip install -e packages/unienv-sim -e packages/unienv-sim-mujoco -e 'packages/unienv-sim-mjx[sim]'
```

Use the current UniEnvPy checkout for masked functional adapters. For NVIDIA
CUDA, install a matching JAX CUDA build separately (the tested build is
`jax[cuda13]==0.12.0.1`). Select a single GPU on mixed-generation machines:

```sh
CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false python examples/first_scene_mjx.py
```

`device="cpu"` selects JAX CPU; `device="cuda:0"` selects a CUDA device. A plugin
install without `[sim]` still supports lightweight discovery. Rendering needs a
separate renderer plugin and its native dependencies.

For native CUDA Warp physics, install the upstream `mujoco-mjx[warp]==4.0.1`
runtime and pass `options={"adapter": {"impl": "warp"}}`. The Warp path supports
zero-DOF worlds, additional collision pairs and rods/cloth/volumes with canonical
vertex state. It has canonical snapshots but no packed native L2 checkpoint or
JAX differentiation. Keep a separate renderer for cameras: MJX-Warp's public
renderer does not honor the portable perspective near-plane clipping contract
in 4.0.1.

## APIs

- **Stateful:** `make_world(scene, physics="mjx", num_envs=N)` and `make_env` with
  the regular nodes. `write_state`, `set_actuator_targets`, `reset(mask=...)` and
  `env.reset(reload=True, mask=...)` take boolean environment masks; stateful
  values for a mask have only the selected rows, in env order. On JAX, opt into
  a native checkpoint with `state(mask=..., include_native=True)` and restore it with
  `write_state` on the same compiled world and selection. Full reloads invalidate
  these checkpoints. For a custom stateful control loop,
  `dt, obs = world.step_with_targets(commands, fields=fields)` combines validated
  physical targets, stepping and named observations in one compiled call. It
  runs physics only (not environment nodes, recorders or other hooks); `mask`
  selects only command writes, and observations remain full-batch.
- **Functional:** build the same world once, then use `world.func_world` and
  `initial()`, `step(s) -> (s, dt)`, `state(s)`, `write_state(s, fields)`,
  `set_actuator_targets(s, ...)`, `step_with_targets(s, ...)`, `reset(s, mask=...)`
  and `reload(s, mask=...)`.
  Functional inputs/outputs stay full-batch, including masked operations. Reset
  restores initial motion/solver state while retaining current model properties;
  reload restores the built model properties too. Both accept a compatible
  `template=MjxState` to implement custom device-side reset or reload policies.
  The core's seeded `SceneSpec` draws and changes to topology are host lifecycle
  operations, not JAX PRNG operations. Rebind functional nodes on a new topology.
- **Functional nodes:** `FuncJointStateNode`, `FuncRootPoseNode`,
  `FuncLinkPoseNode`, `FuncActuatorTargetNode` in `unienv_sim_mjx.nodes`. Targets
  support a fixed-shape staged `ActuatorCommand` for `jit`/`scan`, including
  masked staging and reset. `FuncSensorNode(native_node)` binds the native IMU,
  force/torque, joint effort or range channels from an already built stateful
  scene and reads them from the supplied functional state. Targets
  use the same selection, units, clamping, absolute/delta and normalization
  rules as the generic stateful node. `FuncContact` and `FuncBodyProperties` are
  in `unienv_sim_mjx.components`. The nodes can also be used with UniEnv's
  `FuncWorldNodeBasedNode` on an adapter for the same compiled topology. Task,
  camera, and high-level IK nodes remain on the stateful path.
- **Rendering:** set `render="mjwarp"` (same-GPU pose sharing via DLPack) or
  `render="mujoco"` (pose transfer to its CPU renderer). Direct pipeline render
  calls return the renderer's native arrays; camera observations are on the
  world's JAX device. `render_mask` restricts cameras independently of physics.

## Performance and limits

On runtime load, MJX sets `XLA_PYTHON_CLIENT_PREALLOCATE=false` unless an
`XLA_PYTHON_CLIENT_*` option or `XLA_CLIENT_MEM_FRACTION` was supplied. This
process-wide default is inherited by child processes. JAX reads it when it
creates a GPU client; importing JAX first is fine. If JAX has already created
its GPU client, MJX warns once because the default cannot affect that client.
Set `XLA_PYTHON_CLIENT_PREALLOCATE=false` before the first JAX GPU operation
or set it to `true` before Python starts to restore preallocation.

Set `JAX_COMPILATION_CACHE_DIR` or call
`unienv_sim_mjx.cache.configure_compilation_cache()` before the first
compilation. The helper defaults to `$XDG_CACHE_HOME/unienv_sim/mjx-xla` (or
`~/.cache/unienv_sim/mjx-xla`). Set `compilation_cache_dir` under
`PhysicsSpec.backends["mjx"]["adapter"]` to configure it per world. Use a user-owned cache; cached executable code must be trusted.
Executable reuse depends on model topology, shapes, compiler options and device.

Only the `reload` slot mode is supported. A full scene reload can select a
new choice batch-wide; a masked reload applies only same-topology changes to
selected rows. Mass, inertia, friction, selected joint/dof and drive parameters
can vary by row. Uniform authored object scale is shared by the batch.
MJX has no simulator RNG to seed; the core's scene draws are seeded per row and
reproducible on the same process/device. There is no cross-device bitwise promise.

JAX transformation support is inherited from MJX: `jit`, `vmap`, and `scan`
work on the functional path, but reverse-mode differentiation through MJX's
iterative constraint solver is limited (a one-iteration probe is tested). Contact
transitions are not smooth. Fluids, native IK, arbitrary engine sensor plugins,
heterogeneous geometry within the batch, and cross-backend serialization of native
solver memory are unavailable. For same-backend recording on JAX, `native_state()`
retains device-resident integration arrays and the last-solve inputs for declared
sensors; restore reconstructs the workspace with `mjx.forward`. For pure functional
branching, keep the original immutable `MjxState` value. Warp supports canonical
state, not native checkpoints.

See [VALIDATION.md](VALIDATION.md) for conformance, drift, real assets and
reproducible timings.
