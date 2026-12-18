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
| Remote renderer | The same `sync()` over UniEnv's remote execution | [Remote hosting](../guides/remote-hosting.md) with a masked sync at camera rate. |

A split renderer syncs only when a camera is due, and only for the envs in `render_mask`. Dense camera observations use zero for unrendered `rgb` and `rgb_debug`, NaN for `depth`, `range`, `position` and `normals` (rendered background depth is positive infinity), and `-1` for each `seg_*` output. Each output’s metadata lists `render_env_ids`. Direct `render_pipeline.render(...)` calls instead return compact arrays of just the selected rows.

## The render pipeline

Each camera output can come from a different renderer. `CameraSpec.outputs` maps an output (`"rgb"`, `"depth"`, `"range"`, `"position"`, `"normals"`, `"rgb_debug"` and the four segmentation outputs below) to a selector:

| Selector | Meaning |
| --- | --- |
| `None` | The world's default renderer (the `render` argument, or the physics backend if fused) |
| `"<backend>"` | That backend's first renderer variant |
| `"<backend>.<variant>"` | A named variant, e.g. `"mujoco.filament"` |
| `"overlay"` | Only for `"rgb_debug"`: the core's depth-aware [debug overlay](visualization.md) |

The pipeline renders each renderer once per camera tick, for every camera and output due, then composes. Every output's metadata records the renderer that produced it (`renderer="mujoco.gl"`), plus what the renderer adds through its optional `output_metadata` hook (MuJoCo reports the graphics API and device), so datasets know.

## Camera conventions

The camera frame is OpenCV (+X right, +Y down, +Z forward). Integer coordinates are zero-based pixel centres; `(0, 0)` is the centre of the upper-left pixel. `Intrinsics(fx, fy, cx, cy)` uses pixels. Use `k.cropped(x0, y0)` to rebase a crop and `k.scaled(s)` to resize while preserving image edges (`cx' = s * (cx + 0.5) - 0.5`, likewise for `cy`). A camera can be mounted on a link or frame (`mount=(entity, link)`) and can render at a lower rate (`period`).

The default `Distortion()` is pinhole. `Distortion("equidistant", (k1, k2, k3, k4))` uses OpenCV fisheye (KB4), not pinhole radial distortion. At angle θ from +Z in radians, the normalized image radius is `θ_d = θ (1 + k1 θ² + k2 θ⁴ + k3 θ⁶ + k4 θ⁸)`. Four zeros give an ideal equidistant lens. The debug overlay requires pinhole projection.

A variant with `equidistant` in its `lens_models` uses its native lens. Otherwise, variants advertising `cubemap_faces` (MuJoCo GL and Filament, MJWarp `raytrace` and the reference renderers) use a **cubemap fallback**. Other variants reject the lens at build. Keep using one logical camera: its mount, sampled or runtime pose, period, routes and row mask apply to all internal views. For example:

```python
from unienv_sim import CameraSpec, Distortion, Intrinsics

eye = CameraSpec("eye", (1280, 720), Intrinsics(502.3, 332.7, 639.5, 359.5),
                 distortion=Distortion("equidistant", (0., 0., 0., 0.), max_angle=94.),
                 outputs=dict.fromkeys(("rgb", "range", "seg_entity"), "mujoco.gl"),
                 oversample=1.0)
```

Only faces reached by valid rays are drawn (five here, up to six). Each face spans 90° at `ceil(2 * max(fx, fy) * oversample)` pixels, plus two guard pixels on each side. `CameraSpec.oversample` must be finite and positive. It defaults to 1.0 and **only affects the cubemap fallback**; native lenses ignore it. Raising it reduces sampling error at the cost of quadratically more face pixels. Check `output_metadata` or the build report's `lens_limits` for `lens_route` (`native` or `cubemap`); the latter also reports `cubemap_faces` (the count) and the guarded `cubemap_face_size`.

RGB uses bilinear filtering in linear light. Range and labels use the same nearest texel, never a blend across silhouettes. Face Z converts to range before clipping and logical depth calculation. Native face normals rotate into the camera frame; derived normals and positions use logical rays and range. Subpixel silhouette differences, aliasing and renderer-specific shading can remain; a cubemap is not a single native ray pass.

| Pixel | `rgb` | `depth` (Z, m) | `range` (m) | `position`, `normals` | `seg_*` |
| --- | --- | --- | --- | --- | --- |
| Hit, forward | colour | range × ray Z | distance from optical centre | valid | ID |
| Hit, θ ≥ 90° | colour | NaN | distance from optical centre | valid | ID |
| Miss | background | +inf | +inf | NaN | 0 |
| Outside lens or unrendered row | 0 | NaN | NaN | NaN | −1 |

`unienv_sim.cameras.rays(resolution, intrinsics, distortion)` returns cached OpenCV unit directions `(H,W,3)` and a boolean `(H,W)` validity mask. Pass `xp=torch, device=...` for tensors. Treat both arrays as read-only. `rays_project(points, intrinsics, distortion)` projects camera-frame points. The valid area intersects the monotonic lens domain with `max_angle` (degrees), an optional boolean mask and any [renderer limit](../backends/isaac-lab.md#fisheye-cameras). For non-default lenses `CameraNode` includes `distortion` and the effective `valid` mask alongside `intrinsics` in each output's static metadata. Validity describes the lens, not scene hits.

Request `outputs={"rgb": None, "depth": None, "position": None}` for a per-pixel world-space position map alongside RGB and depth. `CameraNode` returns `position` as float32 `(N, H, W, 3)` in world XYZ metres. Each pixel is unprojected from optical-axis depth (fisheye: range) using the camera intrinsics and the current world pose, including link/frame mounts and runtime camera moves. Misses, out-of-clip values and rows that have not rendered are NaN. `position: None` follows the depth selector (fisheye: range selector) when one is declared; an explicit selector can use any renderer that supports calibrated depth for the scene. Request just `position` to keep the distance pass internal. A matching route is rendered only once.


## Segmentation

Select one or more of these outputs in `CameraSpec.outputs`. Each is an `(N, H, W)` **int32** image.

| Output | One ID per | Example label |
| --- | --- | --- |
| `seg_entity` | Robot, object, slot or deformable | `target` |
| `seg_link` | Canonical link | `target.mug/body` |
| `seg_visual` | Visual mesh or primitive in the asset IR (not a collision shape, triangle or material group) | `arm/upper/shell` |
| `seg_class` | User-assigned semantic class | `gripper` |

Set `semantic="robot"` on a `RobotSpec` (or on an `ObjectSpec` or `DeformableSpec`), and use `AssetOverrides(links={"left_finger": LinkOverride(semantic="gripper")})` to override individual links. Pixels without a class get `0`, like background. All four outputs use `0` for background and `-1` for rows not rendered by that route.

For each camera and renderer the pipeline asks for the finest geometric level needed, then gathers the other requested IDs from that image. `seg_class` requires at least link IDs. If `seg_entity` is the only requested level, Genesis uses its native entity IDs. MuJoCo and MuJoCo Warp expose native geom hits and map directly to the requested level. A renderer must declare a requested level in `seg_levels`; unsupported requests fail at build time.

The core allocates IDs from scene order, canonical link order, visual IR order, and alphabetical class order. IDs do not change with environment row or rebuild. Each slot has one entity ID; each choice has separate link and visual IDs. After building, query the integer-to-label table with `world.render_pipeline.segmentation_labels("front", "link")`. `output_metadata("front", "seg_link")["labels"]` carries the same table; observation-space metadata stores the same integer keys (`labels[int(id)]`).

Entity, slot-choice, camera and output names cannot contain `.` or `/`: those characters separate nested observation keys. Labels are values and may contain both. The former `seg` output has no alias; use `seg_link` for link IDs.

## Capabilities

Each role declares a frozen dataclass of capabilities that `make_world` checks before importing the simulator:

- `PhysicsCapabilities`: `parallel_envs`, `devices`, `seeding`, `deterministic`, `slot_modes`, `per_env_overrides`, `masked_reload`, `body_pose_in_state`, `per_env_collision_toggle`, `loop_closures`, `tendons`, `deformables`, `particles`, `body_properties_per_env`.
- `RenderCapabilities`: `renderers` (the variant names, default first), `outputs`, `seg_levels`, `batched`, `material_channels`, `lighting` (`LightingCapabilities`), `splat_outputs`, `deformable_surfaces`, `debug_draw_separate_pass`, `output_devices` (array placement), `graphics` (drawing APIs and device families), and `variants`: an optional table per variant. For example, Genesis Nyx returns RGB on Torch `cuda` arrays and draws through Vulkan on NVIDIA or AMD (only NVIDIA verified here). Raster can return host arrays and use vendor-neutral OpenGL/EGL or software OSMesa. A variant without its own table inherits the backend's.

The pipeline checks each camera output against the table of the variant that produces it: the output kind, batching, splats and deformable surfaces, and the device of a fused backend. Each routed variant selects its own [lighting rig](lighting-and-alternatives.md) from the scene and its declared lighting capabilities. `world.render_pipeline.lighting_report()` exposes these choices, and `output_metadata(camera, "rgb")["lighting"]` includes the choice, reason and fallbacks. When a camera uses a splat-capable RGB route, its other geometry passes can explicitly use a rigid-only renderer; `includes_splats` in the output metadata identifies each pass's coverage. A depth-tested overlay requires depth that includes splats.

A scene that needs what a backend lacks fails in `make_world` with the backend and the feature named. The [support matrix](../backends/support-matrix.md) is generated from these declarations.

## Example

```python
--8<-- "examples/render_pairing.py"
```

Output:

```text
fused: {'rgb': 'mujoco.gl', 'depth': 'mujoco.gl', 'seg_link': 'mujoco.gl'}
paired: {'rgb': 'reference-camera.points', 'depth': 'reference-camera.points', 'seg_link': 'reference-camera.points'} (2, 64, 96)
mixed: {'rgb': 'mujoco.gl', 'depth': 'mujoco.gl', 'seg_link': 'reference-camera.points'}
ValueError: Backend 'reference-camera' has no physics role
ValueError: Backend 'mujoco' timestep 0.003 does not divide 0.02
```

## Seeding and determinism

The core draws all scene randomization. Simulator-internal randomness is seeded at the granularity the simulator supports, declared as `seeding` (`"none"`, `"global"` or `"per_env"`); finer seeding is never emulated. `deterministic` (`"none"`, `"per_process"`, `"bitwise"`) states what a backend offers, and tests never rely on more.
