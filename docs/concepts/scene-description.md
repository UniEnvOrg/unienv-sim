# Scene Description

A `SceneSpec` says *what* is in the world: robots, objects, object slots, deformables, cameras, lights, environment maps, Gaussian splats and physics settings. It holds no reward, task or algorithm logic (those are [nodes](nodes-and-components.md)), and it is plain data that serializes to and from JSON.

```python
SceneSpec(control_dt, robots=(), objects=(), slots=(), deformables=(), cameras=(),
          lighting=Lighting(), splats=(), physics=PhysicsSpec(), metadata={})
```

## Conventions

The same `SceneSpec` means the same thing on every backend. Each backend converts from these conventions, or raises.

| Convention | Definition |
| --- | --- |
| Units | SI throughout: m, kg, s, rad, N, N·m. Gains are physical (`kp` in N·m/rad, `kd` in N·m·s/rad). |
| Frames | World Z-up, right-handed. A `Pose` is a position plus a quaternion in **w, x, y, z** order. |
| Joint and body order | The asset's canonical order (its kinematic tree, depth-first as authored), recorded in the asset IR. |
| Cameras | OpenCV: x right, y down, z forward. `Intrinsics(fx, fy, cx, cy)` in pixels. |
| Control rate | `control_dt` is shared. Each backend picks its own physics timestep and substeps, which must divide it. |
| Entity names | Unique across robots, objects, slots, deformables, cameras and splats. |

## Specs

| Spec | Describes | Per-environment fields |
| --- | --- | --- |
| `RobotSpec(name, asset, base_pose, fixed_base, initial_joint_positions, overrides, resample_on)` | An articulated robot | `base_pose`, `initial_joint_positions` |
| `ObjectSpec(name, asset, pose, fixed, scale, mass, friction, restitution, overrides, resample_on)` | A rigid object (free, or `fixed=True`), or an articulated prop | `pose`, `scale`, `mass`, `friction`, `restitution` |
| `ObjectSlot(name, choices, p, mode, pose, resample_on)` | A place filled by one of several `ObjectSpec`s per environment | `pose`, the choice, and each choice's own fields |
| `CameraSpec(name, resolution, intrinsics, pose, mount, outputs, near, far, period, resample_on)` | A camera; `outputs` maps each output to the renderer that produces it | `pose` |
| `Lighting(env_map, env_map_intensity, env_map_rotation, lights)` and `LightSpec` | Environment map and explicit lights | drawn at build |
| `PhysicsSpec(gravity, backends)` | Gravity, plus a section per backend (`backends["mujoco"] = {"timestep": 0.002}`) | |
| `DeformableSpec`, `SplatSpec` | Deformable bodies and particle systems; Gaussian splats | |

`asset` is a file path, a mapping of per-backend files, or an already loaded `Asset`; see [Assets](assets.md).

Backend sections of `PhysicsSpec.backends` are merged with `make_world(..., options=...)` and passed to that backend only. A key the backend does not know is an error, so a typo can't be silently ignored.

!!! note "Declared but not simulated yet"
    `DeformableSpec`, `SplatSpec`, environment maps and the `"native"` slot mode are part of the scene format, and `make_world` checks them against capabilities. The composer rejects scenes that require capabilities the selected backend does not declare.

`CameraSpec.intrinsics` accepts an explicit `Intrinsics` or a name previously registered with
`register_intrinsics_preset(name, intrinsics, resolution)`. Register your calibration before calling
`make_world`; presets are process-local and none ship by default. The camera must use the preset's
exact `(width, height)`; there is no implicit rescaling. Unknown names list the registered presets.

## Distributions

Any field typed `Value[...]` takes either a plain value or a distribution: `Fixed`, `Uniform`, `Normal` (optionally clipped) or `Choice` (with optional probabilities). The core, never the backend, samples them per environment, so one seed gives the same scene on every backend.

A pose distribution draws flat `(x, y, z, qw, qx, qy, qz)` rows, so `Uniform` bounds are 7-vectors: `Uniform((0.4, -0.2, 0.3, 1, 0, 0, 0), (0.6, 0.2, 0.3, 1, 0, 0, 0))` varies x and y only. `Choice` over `Pose` objects also works. Quaternion components drawn by `Uniform` or `Normal` are not normalized for you; keep orientation fixed or use `Choice`.


Distributions in asset overrides require `PhysicsCapabilities.per_env_overrides` on the selected
physics backend. See the [override support table](../guides/asset-overrides.md#distributions-in-overrides).

## `resample_on`

Each spec says when its distributions are redrawn:

| Value | Redrawn |
| --- | --- |
| `"build"` | Once per full build (environment construction, and every full reload) |
| `"reload"` | At every reload (also at build) |
| `"reset"` | At every reset of that environment (also at reload and build) |

Sampling is counter-based: every value is a function of the seed, the environment index, that environment's episode count and the field. Resetting env 2 does not change what env 0 draws next, and draws for all selected environments happen in one vectorized call.

## Object slots

An `ObjectSlot` is a place in the scene filled by one of several objects, chosen per environment with the core's seeded streams. The slot's `mode` says how a backend realizes it:

| Mode | Behavior |
| --- | --- |
| `"park"` | Every choice is built in every environment; the active one is placed, the others are frozen, hidden and parked far apart. The default if `"native"` is not declared and `"park"` is. |
| `"native"` | The backend's own per-environment assets. Requires `"native"` in `PhysicsCapabilities.slot_modes`. |
| `"reload"` | One choice for the whole batch per reload: no variety within a batch, and changing it costs a rebuild. |


The composer uses the first declared mode from `native → park → reload` if `mode` is omitted.
An explicit unsupported mode (or an empty `slot_modes` set) is a composition error.
MuJoCo, MJWarp and Genesis declare `park` and `reload`, not `native`.

In the [state](state.md), a slot whose choices share one layout (for example rigid objects) is one entity with the active choice's fields plus `choice`. Otherwise each choice is its own entity `"<slot>.<choice>"` with an `active` flag.

## Example

```python
--8<-- "examples/scene_description.py"
```

Output:

```text
('floor', 'weight', 'target')
[0.88566368 0.93317885 0.95598649 0.9982866 ]
[1 1 0 2]
[0 2] ['floor', 'target']
JSON round trip: park Uniform(low=0.8, high=1.2)
```

`SceneSampler` is what a world uses internally; you only call it directly to inspect draws. A world exposes the same sampler as `world.sampler`, and the values drawn so far through `world.sampled_scene()`.

## Serialization

`scene.to_dict()` returns a JSON-serializable form, and `SceneSpec.from_dict(data)` restores it. Distributions keep their type and parameters.

!!! bug "Known issue: clipped `Normal`"
    On `main`, `SceneSpec.from_dict` raises `TypeError: typing.Any cannot be used with isinstance()` for a `Normal` with `low` or `high` set (Python 3.11 and newer). `to_dict` works, and unclipped `Normal`, `Uniform`, `Choice` and `Fixed` round-trip. Assets loaded from files are stored by reference (their source paths and options), and assets authored as IR are embedded. [Asset overrides](../guides/asset-overrides.md) serialize with the scene, so a scene plus the files it references is one JSON document.
