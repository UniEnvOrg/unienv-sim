# Scene Description

A `SceneSpec` says *what* is in the world: robots, objects, object slots, deformables, cameras, lighting, Gaussian splats and physics settings. It holds no reward, task or algorithm logic (those are [nodes](nodes-and-components.md)), and it is plain data that serializes to and from JSON.

```python
SceneSpec(control_dt, robots=(), objects=(), slots=(), deformables=(), cameras=(),
          lighting=Lighting(), splats=(), physics=PhysicsSpec(), metadata={}, native_elements=(), owners={})
```

Nodes may edit `world.scene` before it freezes; see [Scene Composition](scene-composition.md).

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
| `RobotSpec(name, asset, base_pose, fixed_base, initial_joint_positions, overrides, resample_on, …)` | An articulated robot | `base_pose`, `initial_joint_positions` |
| `ObjectSpec(name, asset, pose, fixed, scale, mass, friction, restitution, overrides, resample_on, …)` | A rigid object (free, or `fixed=True`), or an articulated prop | `pose`, `mass`, `friction`, `restitution` (scale is typically structural) |
| `ObjectSlot(name, choices, p, mode, pose, resample_on)` | A place filled by one of several `ObjectSpec`s per environment | `pose`, the choice, and each choice's own fields |
| `CameraSpec(name, resolution, intrinsics, pose, mount, outputs, near, far, period, resample_on)` | A camera; `outputs` maps each output to the renderer that produces it | `pose` |
| `Lighting(background, dome, lights, exposure_ev100)` or `Alternatives[Lighting]` | [Lighting rigs](lighting-and-alternatives.md) selected per renderer variant | `Value` fields drawn at build and reload |
| `PhysicsSpec(gravity, backends)` | Gravity, plus a section per backend (`backends["mujoco"] = {"adapter": {"timestep": 0.002}}`) | |
| `DeformableSpec`, `SplatSpec` | Deformable bodies and particle systems; Gaussian splats | |

`asset` is a file path, a mapping of per-backend files, or an already loaded `Asset`; see [Assets](assets.md).

Set `ObjectSpec(..., render_visibility="hidden_from_camera")` to hide a floor or
other object from primary OVRTX RGB rays while retaining its depth, segmentation,
indirect lighting and physics. This build-time option is recorded and replayed;
`"normal"` is the default. Other renderers (including MuJoCo GL) warn and keep
it visible. This does **not** cast shadows on the HDRI. For an experimental
two-pass approximation see `scripts/shadow_composite/README.md` in the repository.

Set `RobotSpec(..., disable_gravity=True)` or `ObjectSpec(..., disable_gravity=True)` to cancel gravity on that
entity without changing scene gravity. An `Embodiment` also accepts `disable_gravity=True` in `robot_spec()` or
`attach()`. The setting is fixed at build time, not sampled per environment. The default `False` leaves asset-authored
gravity settings alone. MJCF `gravcomp` is carried per link in asset IR and through USD export. PhysX supports full
cancellation only, and Genesis supports a uniform coefficient across an entity. MuJoCo, MJWarp and MJX also preserve
MJCF `actuatorgravcomp` and its joint force clamp. Genesis and the Isaac backends refuse that routing because their
adapter paths cannot preserve the clamp. The explicit entity switch always requests full cancellation, bypassing any
authored actuator routing.

On MuJoCo, MuJoCo Warp and Genesis, use one positive uniform `ObjectSpec.scale` per object (or slot choice):
`2.0` and `(2.0, 2.0, 2.0)` are equivalent. Anisotropic scale is not supported. The factor resizes both the visuals and
colliders about the asset frame, without scaling the scene pose. Doubling size at the same density makes the object
eight times as massive; give `ObjectSpec.mass` to set the final mass in kilograms. A scale change needs a full reload.
MuJoCo and MuJoCo Warp reject per-environment scale distributions; `Fixed` is allowed.

Backend sections of `PhysicsSpec.backends` are merged with `make_world(..., options=...)` and passed to that backend only. A key the backend does not know is an error, so a typo can't be silently ignored.

!!! note "Backend capabilities"
    Deformables, splats and `"native"` slots require the corresponding backend capability. For example, MuJoCo Warp supports splat rendering but not splat segmentation. See the [support matrix](../backends/support-matrix.md).

`CameraSpec.intrinsics` accepts an explicit `Intrinsics` or a name previously registered with
`register_intrinsics_preset(name, intrinsics, resolution)`. Register your calibration before calling
`make_world`; presets are process-local and none ship by default. The camera must use the preset's
exact `(width, height)`; there is no implicit rescaling. Unknown names list the registered presets.

## Distributions

Fields typed `Value[...]` can take a plain value or, where the backend supports variation, a distribution: `Fixed`, `Uniform`, `Normal` (optionally clipped) or `Choice` (with optional probabilities). The core, never the backend, samples them per environment, so one seed gives the same scene on every backend.

A pose distribution draws `(x, y, z, qw, qx, qy, qz)` rows. Use `Pose` bounds for `Uniform`, a `Pose` mean and optional bounds for `Normal`, or `Choice` over `Pose` objects. Flat 7-component bounds still work. Drawn quaternions are normalized; component sampling is not uniform over 3D rotations. Use `Choice` for a set of exact orientations.


Distributions in asset overrides require `PhysicsCapabilities.per_env_overrides` on the selected
physics backend. See the [override support table](../guides/asset-overrides.md#distributions-in-overrides).

## `resample_on`

Entity and camera specs use `resample_on` to control when their distributions are redrawn:

| Value | Redrawn |
| --- | --- |
| `"build"` | Once per full build (environment construction, and every full reload) |
| `"reload"` | At every reload (also at build) |
| `"reset"` | At every reset of that environment (also at reload and build) |

Sampling is counter-based: every value is a function of the seed, the environment index, that environment's episode count and the field. Resetting env 2 does not change what env 0 draws next, and draws for all selected environments happen in one vectorized call.

Native setters stay available where the backend does not need extra storage. With Genesis, MJWarp and MJX, an authored
property or distribution reserves the native rows needed for its field. If you intend to call `BodyProperties.set` later
for an otherwise undeclared property, pass `options={"runtime_body_properties": True}` when building the world.
MuJoCo-family mass, inertia and armature edits can recompute model constants even without rebuilding the world;
use `resample_on="build"` if you only need a draw for each build.

## Object slots

An `ObjectSlot` is a place in the scene filled by one of several objects, chosen per environment with the core's seeded streams. The slot's `mode` says how a backend realizes it:

| Mode | Behavior |
| --- | --- |
| `"park"` | Every choice is built in every environment; the active one is placed, the others are frozen, hidden and parked far apart. The default if supported. |
| `"native"` | The backend's own per-environment assets. Requires `"native"` in `PhysicsCapabilities.slot_modes`. |
| `"reload"` | One choice for the whole batch per reload: no variety within a batch, and changing it costs a rebuild. |


The composer uses the first declared mode from `park → native → reload` if `mode` is omitted.
An explicit unsupported mode (or an empty `slot_modes` set) is a composition error.
MuJoCo, MJWarp, Genesis, Newton and OvPhysX declare `park` and `reload`; MJX declares only `reload`.
MJWarp also supports [native rigid slots](../backends/mujoco-warp.md#native-rigid-slots).
Use `mode="native"` for many free, single-link choices: each slot shares one body across its choices,
with geometry and mass selected per environment. Use `park` for fixed or articulated choices, explicit
contact pairs or the CPU sidecar. With four or fewer choices, step-only savings are usually small.

In the [state](state.md), a slot whose choices share one layout (for example rigid objects) is one entity with the active choice's fields plus `choice`. Otherwise each choice is its own entity `"<slot>.<choice>"` with an `active` flag.

`write_state` patches a shared slot: changing `choice` keeps omitted fields, including pose and twist
(zero twist for fixed roots). From an empty slot, omitted fields start at the new choice's defaults,
including its sampled pose composed with the slot pose and zero twist. Split choices keep their own
state. A `reload` slot accepts its current index but changing it requires a scene reload. Mismatches
raise `SelectionError` for host values; device values are not checked outside debug mode and cannot
change reload topology.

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

Typed lights and ranked alternatives (including override pins) also round-trip. Assets loaded from files are stored by reference (their source paths and options), and assets authored as IR are embedded. [Asset overrides](../guides/asset-overrides.md) serialize with the scene, so a scene plus the files it references is one JSON document.

## Deformables

Use `DeformableSpec` with a `Rod`, `ClothGrid`, `VolumeGrid`, or `ParticleBlock`, or supply an authored
rest mesh. Geometry and canonical vertex IDs are fixed at build; `pose` can vary per environment.
`Attachment([0, 3], "fixture", "body")` binds vertices to the named link at their initial offsets.
For particles, declare a `particle_kind` and `max_particles` explicitly. Consult the
[deformable contract](../design/index.md#deform) and [support matrix](../backends/support-matrix.md)
before choosing a physics backend or renderer.

```python
--8<-- "examples/deformables.py"
```

Output:

```text
Rest mesh: 20 vertices, 24 triangles
Both sheets sag: True
Only env 1 reset: True
```

On `ClothGrid`, `visual_material` replaces `color` without changing physics. Use a
static opaque `PBRMaterial` and specify `uv_tile_m` (positive metres per square tile),
or read both from a fabric package:

```python
from unienv_sim import ClothGrid, DeformableSpec
from unienv_sim_collection.scenes import cloth_visual

fabric, tile = cloth_visual("material/woven_linen@0.1.0")
towel = DeformableSpec("towel", "cloth", ClothGrid((.40, .30), (30, 20)),
                       visual_material=fabric, uv_tile_m=tile, uv_offset=(.25, 0.))
```

UVs start at the minimum local rest X,Y, increase by one per tile and add
`uv_offset` in tiles. They repeat outside [0,1] and stay with the vertices as the
sheet folds. Both sides use the same material. Texture files are referenced by
path; keep them accessible to the renderer during replay. A missing tile size is
a `ValueError`. Other geometry, transparency, imported sampler descriptors and
unsupported render routes raise `output.cloth_material.unsupported` rather than
silently reverting to `color`.

- `mujoco.gl` (fused or split) uses a native flex texture. The build report
  records classic shading approximations, including baked occlusion, scalar
  metallic/roughness and dropped normal maps.
- Split `ovphysx.ovrtx` and `isaaclab-newton.ovrtx` use the same USD Preview
  Surface graph as rigid meshes, including normal and packed ORM maps.
  Recording a physics-only MJWarp episode needs no renderer.

For a towel, `DeformableMaterial(thickness=.002, contact_thickness=.008)`
uses 2 mm for areal mass and elasticity but asks for 8 mm between contacting
cloth layers (4 mm to a rigid surface). `contact_thickness` is optional,
positive, in metres, and for cloth only. Do not also set `radius` or a native
radius override. Leaving it unset keeps the legacy solver-specific offsets.
Enable `DeformableSpec.self_collision` separately. See the
[unpinned fold comparison](../design/index.md#towel-fold) and
[cloth contact sensor](sensors.md#cloth-contact).

### Ranked backdrops

`SceneSpec.backdrop` is an `Alternatives` of `SplatBackdrop(SplatSpec(...))`,
`MeshBackdrop(asset, pose=Pose(...))`, and `HDRIBackdrop(Background(texture=...))`.
The highest supported option is selected separately for each routed renderer
variant. `None` leaves the scene unchanged and may also be the value of an explicit fallback option. Ordinary `SceneSpec.splats` are
independent. A fixed room mesh can occlude foreground geometry and contributes
rendered depth; it has no collisions, physics state, or mount frames. Its entity,
link, visual and class segmentation labels use the reserved `_backdrop` namespace,
separate from empty sky (0). An HDRI replaces the visible sky, not illumination.

```python
backdrop = Alternatives(
    Alternative(100, SplatBackdrop(SplatSpec("room", "room.ply")), "splat"),
    Alternative(50, MeshBackdrop("room.usd"), "mesh"),
    Alternative(0, HDRIBackdrop(Background(texture="studio.exr", intensity=500.)), "sky"),
    overrides={"mujoco.gl": "mesh"},
)
```

MuJoCo GL/Filament, MJWarp and Blender accept mesh backdrops; MJWarp also
accepts 3DGS PLY backdrops on routes without segmentation. Unsupported kinds,
coupled dome/background rendering where a dome is active, and non-fixed
backdrop poses are refused. A pinned but refused option is an error. Inspect
`world.render_pipeline.backdrop_report()` or output metadata `backdrop` for
the selected option and the parity rung and reason for any refused options.
`includes_splats` identifies outputs that see a splat backdrop.

### Tetrahedral rest geometry from surfaces

For a deformable `volume`, a closed, consistently oriented triangle surface
with an interior star center can be tetrahedralized exactly without an external
program. For other closed manifold surfaces, install the optional
[fTetWild](https://github.com/wildmeshing/fTetWild) CLI (MPL-2.0) and point
`UNIENV_SIM_FTETWILD` to it (or put `FloatTetwild_bin` on `PATH`). An explicitly
provided tetrahedral NPZ remains supported without fTetWild.

Use a seeded build of fTetWild. For example, with upstream revision `8118f81`
and its Geogram dependency, build without TetGen (`LIBIGL_WITH_TETGEN=OFF`)
with TBB enabled (`FLOAT_TETWILD_ENABLE_TBB=ON`). In the Geogram dependency's
`src/lib/geogram/basic/algorithm.h`, replace the `std::random_device rng;`
and `std::mt19937 urng(rng());` in `GEO::random_shuffle` with
`std::mt19937 urng(0);` before building. UniEnv also uses one thread and
supplies a fixed insertion order. The driver refuses a result if two runs
produce different canonical connectivity or coordinates.

Cached results are keyed by source content, topology settings, and the external
binary digest. UniEnv rejects non-manifold or inconsistently wound input with
repair guidance and checks the generated boundary and solid volume before
caching; it does not silently fill holes or reinterpret open surfaces.
