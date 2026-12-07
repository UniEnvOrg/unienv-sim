# Worlds and Renderers

Simulating and rendering are separate **roles**. A backend provides a physics role, a render role, or both, each with its own capability table. Any physics world can be paired with any renderer.

| Role | Interface | What it does |
| --- | --- | --- |
| Physics | `SimWorld` (a UniEnv `World`) | Owns the simulator: builds the scene, steps it, exposes `state()` / `write_state()`, sets actuator targets, keeps the canonical ↔ native index maps |
| Render | `Renderer` | Builds visuals, takes poses through `sync()`, renders camera outputs with `render()` |

## The world is the handler

Each physics backend writes one `SimWorld` subclass. Everything that must live in one place lives there: the simulator, the index maps between canonical and native order, cache invalidation after a state write, reset masks, and both reload stages. Nothing else writes simulator state.

The core implements UniEnv's World lifecycle on top of a few backend hooks:

| Lifecycle call | What the core does | Backend hook |
| --- | --- | --- |
| `reload()` | Samples the build-time scene, calls `build` with both lazy asset sets | `build(scene, sample, physics_assets, visual_assets, roles)` |
| `reload_stage2()` | Lets nodes edit the built, not yet compiled scene | `prepare(mask)` |
| `after_reload()` | Compiles, then writes the sampled initial state | `compile()`, then `write_state` |
| `reset(mask)` | Samples reset-time fields for the selected envs, restores their initial state | `reset_envs`, `apply_reset_sample`, `write_state` |
| `step()` | Advances by `world_timestep` | `step()` |
| masked `reload(mask)` | Rebuilds only some envs (with the `masked_reload` capability) | `reload_envs(sample, mask)` |

`make_env` drives this lifecycle for you: it runs `reload`, `reload_stage2` and `after_reload` during construction so the node spaces are immediately available. To drive a world directly, call those three yourself, as the [State](state.md) example does.

The backend sets `world_timestep` (its physics step times its substeps); `make_world` checks that it divides the scene's `control_dt`. `world.native` is the backend's own handle (for MuJoCo, `(MjModel, tuple[MjData, ...])` after compilation), for [native nodes](nodes-and-components.md#native-nodes).

## Fused and paired

| Pairing | How state reaches the renderer | When |
| --- | --- | --- |
| **Fused**: one backend, both roles | It doesn't: the backend renders its own scene, with no sync and no copies. | The default when `render` is omitted and the physics backend has a render role. |
| **Paired**: two backends in one process | Before a camera renders, the pipeline calls the renderer's `sync()` with the selected envs' state, including `body_pose` (from forward kinematics if the physics backend doesn't fill it). | `make_world(scene, physics="mujoco", render="reference-camera")` |
| Remote renderer | The same `sync()` over UniEnv's remote execution | Planned: `make_world` raises `NotImplementedError` for `physics_host` / `render_host` on `main`. |

A split renderer syncs only when a camera is due, and only for the envs in `render_mask`. Dense camera observations use zero for unrendered `rgb` and `rgb_debug`, NaN for `depth` and `normals` (rendered background depth is positive infinity), and `-1` for `seg`. Each output’s metadata lists `render_env_ids`. Direct `render_pipeline.render(...)` calls instead return compact arrays of just the selected rows.

## The render pipeline

Each camera output can come from a different renderer. `CameraSpec.outputs` maps an output (`"rgb"`, `"depth"`, `"seg"`, `"normals"`, `"rgb_debug"`) to a selector:

| Selector | Meaning |
| --- | --- |
| `None` | The world's default renderer (the `render` argument, or the physics backend if fused) |
| `"<backend>"` | That backend's first renderer variant |
| `"<backend>.<variant>"` | A named variant, e.g. `"mujoco.filament"` |
| `"overlay"` | Only for `"rgb_debug"`: the core's depth-aware [debug overlay](visualization.md) |

The pipeline renders each renderer once per camera tick, for every camera and output due, then composes. Every output's metadata records the renderer that produced it (`renderer="mujoco.gl"`), plus what the renderer adds through its optional `output_metadata` hook (MuJoCo reports the graphics API and device), so datasets know. Segmentation labels are entity and link names (`"arm/upper"`), the same whichever renderer produced them; retrieve the integer-to-label mapping with `world.render_pipeline.segmentation_labels(camera_name)` after the world is built. The `seg` output’s observation metadata also includes `labels`, with JSON-friendly string keys.

Cameras use the OpenCV convention and explicit pinhole `Intrinsics`. Depth is in metres along the optical axis, `inf` for background. A camera can be mounted on a link or frame (`mount=(entity, link)`) and can render at a lower rate (`period`).

## Capabilities

Each role declares a frozen dataclass of capabilities that `make_world` checks before importing the simulator:

- `PhysicsCapabilities`: `parallel_envs`, `devices`, `seeding`, `deterministic`, `slot_modes`, `per_env_overrides`, `masked_reload`, `body_pose_in_state`, `per_env_collision_toggle`, `loop_closures`, `tendons`, `deformables`, `particles`, `body_properties_per_env`.
- `RenderCapabilities`: `renderers` (the variant names, default first), `outputs`, `batched`, `pbr`, `lighting` (`LightingCapabilities`), `splats`, `deformable_surfaces`, `debug_draw_separate_pass`, `devices`, and `variants`: an optional table per variant (for example, Genesis's `nyx` variant outputs only RGB and runs only on CUDA, while `raster` also runs on CPU). A variant without its own table inherits the backend's.

The pipeline checks each camera output against the table of the variant that produces it: the output kind, batching, splats and deformable surfaces, and the device of a fused backend. Each routed variant selects its own [lighting rig](lighting-and-alternatives.md) from the scene and its declared lighting capabilities. `world.render_pipeline.lighting_report()` exposes these choices, and `output_metadata(camera, "rgb")["lighting"]` includes the choice, reason and fallbacks. When a camera uses a splat-capable RGB route, its other geometry passes can explicitly use a rigid-only renderer; `includes_splats` in the output metadata identifies each pass's coverage. A depth-tested overlay requires depth that includes splats.

A scene that needs what a backend lacks fails in `make_world` with the backend and the feature named. The [support matrix](../backends/support-matrix.md) is generated from these declarations.

## Example

```python
--8<-- "examples/render_pairing.py"
```

Output:

```text
fused: {'rgb': 'mujoco.gl', 'depth': 'mujoco.gl', 'seg': 'mujoco.gl'}
paired: {'rgb': 'reference-camera.points', 'depth': 'reference-camera.points', 'seg': 'reference-camera.points'} (2, 64, 96)
mixed: {'rgb': 'mujoco.gl', 'depth': 'mujoco.gl', 'seg': 'reference-camera.points'}
ValueError: Backend 'reference-camera' has no physics role
ValueError: Backend 'mujoco' timestep 0.003 does not divide 0.02
```

## Seeding and determinism

The core draws all scene randomization. Simulator-internal randomness is seeded at the granularity the simulator supports, declared as `seeding` (`"none"`, `"global"` or `"per_env"`); finer seeding is never emulated. `deterministic` (`"none"`, `"per_process"`, `"bitwise"`) states what a backend offers, and tests never rely on more.
