---
title: "UniEnv Sim: one scene, many simulators (design draft)"
---

**Design draft** · **UniEnv** · **2026-12-06**

# UniEnv Sim: one scene, many simulators

One scene description, one state, observation and action contract, and one control and visualization stack across MuJoCo, MJX, MuJoCo Warp, Genesis, Isaac Sim / Lab and Blender, while still letting a task use each simulator's own features.

- [1. Goals and principles](#goals)
- [2. Architecture](#arch)
- [3. Scene description (SceneSpec)](#scene)
- [4. Asset pipeline and conversion](#assets)
- [5. Unified state](#state)
- [6. Deformables and particles](#deform)
- [7. Observations](#obs)
- [8. Actions and the control stack](#act)
- [9. Native code and universal visualization](#native)
- [10. Backends, capabilities and components](#backends)
- [11. Processes and environments](#process)
- [12. Verification](#verify)
- [13. What using it looks like](#example)
- [14. Lessons from RoboVerse](#roboverse)
- [15. Roadmap](#roadmap)
- [16. Backend plugins](#plugins)
- [17. Tasks, success and recording](#tasks)
- [18. Repository and engineering](#repo)
- [19. Decisions](#decisions)

<a id="goals"></a>

## 1. Goals and principles

RoboVerse showed that wrapping a dozen simulators behind one handler is possible, and also that breadth without verification collapses: 3,021 of their 3,083 task classes failed their own replay gate at 1.0. UniEnv already has the pieces RoboVerse had to build late: a composable World / WorldNode system with a functional twin, space metadata, remote execution and dataset tooling. The design below builds on those pieces.

1. **A handler-style World at the core, components around it**

    Each simulator is a `World` that acts as its handler: one object owning the simulator, the canonical index maps, cache invalidation and a batched per-step state snapshot. Everything portable (joint state, poses, controllers, tasks, visualization) is written *once* against that interface. Only what a simulator alone can produce (cameras, contacts, randomization of physical properties, particles) is a per-backend component, present only where supported: a missing feature is a missing component, not a stub method. **Simulating and rendering are separate roles**: a backend may provide either or both, so a render-only backend (Blender) or a physics-only one (MJX) fits without pretending to do the other.

2. **One description, one meaning**

    Units, frames, quaternion order, joint order and actuator gains are defined once, in SI units, and each backend adaptor converts them. The same `SceneSpec` means the same thing on every backend, or the adaptor raises an error.

3. **Built-in control by default, shared control when it must match**

    End-effector and delta control use each backend's built-in controller by default, held to one shared definition of the action. Where a backend has none (MuJoCo, MJX, MJWarp), or where identical joint targets across simulators matter (comparisons, parity checks), a backend-independent solver (PyRoki / cuRobo) is used instead.

4. **A native escape hatch**

    A node may be written for one backend (Blender compositing, Isaac RTX settings, Genesis MPM fluids). It states the backends it runs on and gets the native handle; tasks stay portable if they only *optionally* use such nodes.

5. **Fail fast, never silently differ**

    Backends declare capabilities. Composing a scene or node set that needs something a backend lacks fails at build time, naming the backend and the feature.

6. **"Supported" means verified**

    The support matrix is generated from automated checks: asset round-trip checks, simulator-to-simulator drift checks and demo replay. It is never written by hand.

<a id="arch"></a>

## 2. Architecture

![Layered architecture](img/architecture.svg)

Arrows point from what uses something to what it uses. Tasks talk only to generic nodes and components. Generic nodes talk only to the physics World's required interface; cameras talk to a renderer. Components are the only per-backend code above the World, and native nodes are the declared exception to portability.

### The World is the handler

Each backend with a physics role writes one `World` class with a required interface. This is the part that belongs in a single object: the simulator, the index maps between canonical and native order, cache invalidation after a state write, reset masks and both reload stages all live here, and nothing else writes simulator state.

```python
class SimWorld(World):                                    # the physics role
    def build(self, scene: SceneSpec, physics_assets: Assets, visual_assets: Assets, roles: set[str]) -> None: ...
    def step(self) -> float: ...
    def state(self) -> StateDict: ...                      # nested dict, L0 + L1, batched, cached per step
    def write_state(self, fields: StateDict, mask=None) -> None: ...   # any subtree
    state_space: DictSpace                                 # set after build; describes state()
    def set_actuator_targets(self, entity: str, kind: str, values, actuator_ids=None, mask=None) -> None: ...
    index: IndexMaps                                       # canonical ↔ native joints and bodies
    capabilities: PhysicsCapabilities
    native: Any                                            # mjModel/mjData, gs.Scene, Isaac stage, bpy scene
```

| Layer | Written by | Contents | Cost to a new backend |
| --- | --- | --- | --- |
| **Physics World (handler)** | each physics backend, once | The interface above, plus SceneSpec building from the assets it is given. | Required for the physics role. A few hundred lines for a simple simulator. |
| **Renderer** | each render backend, once | The renderer interface below: build visuals, take poses, render cameras. | Required for the render role. |
| **Generic nodes** | the core, once | `JointState`, `LinkPose` / `EEFPose`, end-effector and delta controllers, task helpers, recording, the viewer. Views over `world.state()`; they never call the simulator directly. | Free: works as soon as the World does. |
| **Components** | a backend, or a third party | What only a backend can produce. Physics role: `Contact`, `IMU`, `Tactile`, `BodyProperties` (mass, friction, restitution), `Particles`, `Deformables`. Render role: `VisualMaterials` (texture and material randomization). Cameras are not a component: the generic `CameraNode` asks the render pipeline, which calls each renderer's `render()`. Each is a versioned contract tied to a declared capability. | Optional, one per feature the simulator has. |
| **Overrides** | a backend | A native version of a generic node for speed (e.g. MJWarp reading link poses straight from its GPU arrays), held to the generic node's contract and tested against it. | Optional; only for hot paths. |

### Physics and rendering are separate roles

A backend declares a **physics role**, a **render role**, or both, each with its own capability table. Blender is render-only; MJX is physics-only; MuJoCo, MuJoCo Warp, Genesis and Isaac have both. Any physics World can be paired with any renderer:

```python
class Renderer:                                              # the render role
    def build(self, scene: SceneSpec, physics_assets: Assets, visual_assets: Assets, roles: set[str]) -> None: ...
    def sync(self, state: StateDict, mask=None) -> None: ...   # poses, joint state, vertices
    def render(self, requests: dict[str, set[str]], mask=None) -> dict: ...  # camera → outputs wanted; one call per tick (Section 9)
    capabilities: RenderCapabilities
    native: Any                                                    # bpy scene, RTX settings, Nyx handle

world = make_world(scene, physics="mjwarp", render="genesis", num_envs=64)
```

**One `build` for every backend.** Every backend always receives **both** asset sets, plus `roles`: the roles it is being used for in this pairing (`{"physics"}`, `{"render"}` or both). The backend decides what to load from that:

- **Both roles** (fused, e.g. Genesis doing both): one object with both the physics and the render methods, built **once**. The two sets may come from different files (`genesis:physics` URDF, `genesis:render` GLB): every visual is keyed by its canonical link name, and the backend attaches it to the physics link with that name.
- **`{"physics"}`**: normally loads only the physics assets, but can still use the visual ones when it has a reason, e.g. its own debug viewer (a cheap proxy, Section 4).
- **`{"render"}`**: normally loads only the visual assets and places links from the poses it receives; it can still read collision geometry, e.g. to render `geometry="collision"` depth for debugging.

Passing both sets is free because the asset sets are **lazy** (Section 4): nothing is exported or converted until the backend asks for it.

| Pairing | How state reaches the renderer | When |
| --- | --- | --- |
| **Fused**: one backend, both roles | Not at all: the backend renders its own scene. No sync, no copies, and native features that need both (Genesis Nyx rendering MPM surfaces, Isaac RTX reading PhysX through Fabric) keep working. | The default whenever `render` is omitted or names the physics backend. |
| **Same process**, two backends | `sync()` gets the state dictionary zero-copy on the same GPU (DLPack); only the fields the renderer needs: link poses, deformable vertices, particle surfaces. | E.g. Genesis physics with MJWarp's cheap batched cameras when VRAM is tight. |
| **Remote** renderer | The same `sync()` over UniEnv's remote execution (Section 11), usually for a subset of envs (a `mask`) at the camera rate. | Blender (Python 3.13), Isaac RTX next to a non-Isaac physics process, offline re-rendering of recorded state. |

- **Env selection is a boolean mask everywhere**, as in UniEnv's `reset(mask=...)`: `write_state`, `set_actuator_targets`, `sync` and `render` all take an optional `mask` of shape (N,), `None` meaning all envs. Calls that return per-env data for a mask return the selected rows, in env order, the same as UniEnv's masked `reset` does with observations.
- **Sensors are assigned to a role.** Contact, IMU, tactile, joint torque and ray casts against collision geometry belong to physics. RGB, depth, segmentation and normals belong to rendering. Depth exists in both forms, so its metadata says which geometry it saw (`geometry="visual"` or `"collision"`).
- **Segmentation labels** are scene entity and link names, so they mean the same thing whichever renderer produced them.
- **The renderer needs link poses for every env it renders.** If the physics backend doesn't fill the optional `body_pose` field, the core computes it with forward kinematics from the joint state and the asset IR, so any physics backend can feed any renderer.

### Why not put everything in the handler

RoboVerse's MetaSim puts every feature on its handler. A required core does belong in one object, and the World above is exactly that. Optional features don't, for these reasons:

Legend: ✅ supported · 🟡 partial · ❌ unsupported.

| Concern | Everything in the handler | Core handler + components (this design) |
| --- | --- | --- |
| A third party extends a backend it doesn't own | ❌ Subclass the handler; two extensions can't be combined | ✅ Register a component; extensions combine |
| A backend lacks a feature | ❌ `NotImplementedError` at run time | ✅ The component is absent, visible at composition |
| Many instances with their own config (cameras, sensors) | 🟡 Lists in the scenario plus handler code paths | ✅ Objects with their own spaces, metadata and lifecycle priority |
| Per-step performance | ✅ One batched read per step | ✅ Kept: generic nodes read the World's one batched snapshot |
| Cross-cutting invariants | ✅ One place | ✅ Kept: they live in the World; components write state only through it |

Isaac Lab (one `SimulationContext`, separate asset and sensor classes) and MuJoCo (a core engine plus plugins) have the same shape, and RoboVerse's own 1.0 roadmap moves toward a narrow kernel and one capability declaration per backend.

<a id="scene"></a>

## 3. Scene description (SceneSpec)

A plain, serializable (JSON / YAML) description of *what* is in the world. It holds no reward, task or algorithm logic; those are nodes. A backend's World consumes it in `reload` and `reload_stage2`: entities are added in the first stage, and supported per-environment variation (e.g. materials, textures) is applied in the second, before the backend compiles or starts.

| Convention | Definition (fixed across all backends) | Why |
| --- | --- | --- |
| Units | SI throughout: m, kg, s, rad, N, N·m. Gains are stated physically: `kp` in N·m/rad, `kd` in N·m·s/rad. | Isaac's USD drives are per degree; MuJoCo's position actuators fold the gain into `gainprm`. The adaptor converts. |
| World frame | Z-up, right-handed; poses as position plus quaternion **wxyz**; meshes declared Z-up or Y-up and converted on import. | Matches UniEnv's existing adaptors and Genesis / MuJoCo; glTF is Y-up. |
| Joint and body order | The asset's kinematic-tree order (depth-first, as authored), written into the asset IR. Each backend adaptor keeps a permutation to and from its native order. | RoboVerse used alphabetical order, and Newton dropping bodies changed tensor widths. Ours is fixed by the asset, not the backend. |
| Cameras | OpenCV convention (x right, y down, z forward) with a 3×3 intrinsics matrix. Images are HWC uint8 RGB; depth is metres along the optical axis. | Matches real-camera adaptors such as the ZED, so sim and real share a schema. |
| Batching | Always batched: `num_envs >= 1` (never `None`), and every state field, observation and action is shaped `(N, ...)`, so all code is written once against batched shapes; one simulated environment is `N = 1`. | Real robots stay unbatched in UniEnv (`batch_size=None`); a simulated env's spaces are the batched form of the real robot's per-environment schema, and UniEnv's `BatchifyWrapper` / `UnBatchifyWrapper` bridge the two (e.g. a policy trained in batched sim runs on the robot as `N = 1`). |
| Per-env variation | Supported `Value` fields may be distributions (`Uniform`, `Choice`, ...) sampled per env. A `resample_on` setting says when: build, reload, or reset. | Maps to Isaac's prestartup / startup / reset events and to Genesis batched properties for fields the adapter declares; heterogeneous slot assignment is build-only. |
| Seeding | All scene randomization (poses, masses, materials, slot choices) is drawn by the core from per-env seeded streams, never by a backend. | One seed gives the same sampled scene on every backend. |
| Timesteps | The control rate is shared; each backend picks its physics `dt` and substeps (MuJoCo might use 2 ms, PhysX 1/120 s), recorded in metadata. | Matching `dt` exactly would force every backend onto its worst-case step. |
| Backend overrides | `PhysicsSpec.gravity` and `SceneSpec.control_dt` are portable. `PhysicsSpec.backends` and `RenderSpec.backends` hold native option groups selected by backend or family. Invalid or unsupported fields for a matched role are errors. | Allows native tuning without pretending that solver controls are portable. |

### Rigid object scale

`ObjectSpec.scale` acts on local asset lengths, not the object or slot's scene placement. A uniform factor `s` scales
both collision and visual geometry, local frames and prismatic coordinates. It preserves density: by default mass
scales as `s³` and the inertia tensor as `s⁵`. `ObjectSpec.mass`, when provided, is an absolute mass in kilograms,
not a factor: it replaces the object's scaled mass and adjusts inertia by the same mass ratio. A sampled per-link
mass override is applied after the whole-object shorthand; do not combine the two if the total must stay exact.
Asset overrides are in asset units before `ObjectSpec.scale`. `AssetOverrides.scale` is a separate asset-editing
operation that preserves mass, not density.

MuJoCo, MuJoCo Warp and Genesis require one positive uniform scale per object or slot choice per full build. Use a
scalar or a `Vec3` with all components equal. Changing the factor requires a full reload. MuJoCo and MuJoCo Warp
reject distributions other than `Fixed` at composition: model geometry and acceleration structures are shared across
environments, even though some physical properties can be varied per row.

### Nodes contribute to the scene

The scene passed to `make_world` is the base (robot, table, lights). Nodes may add to it while they are constructed, so a task brings its own objects and cameras instead of every user wiring them into the base scene:

```python
world = make_world(base_scene, physics="genesis", num_envs=64)

class PickPlace(TaskNode):
    def __init__(self, world, name):
        super().__init__(world, name)
        world.scene.add_object(ObjectSpec("mug", Asset.load("objects/mug.glb"), pose=Uniform(...)), owner=self)
        world.scene.add_camera(CameraSpec("wrist", ..., mount=("arm", "tcp")), owner=self)

env = make_env(world, [JointStateNode(world, "arm_state", entity="arm"), PickPlace(world, "task")])  # scene freezes here
```

| Rule | Behavior |
| --- | --- |
| Open until frozen | `world.scene` accepts structural changes (add, remove or replace any element, set lighting or physics settings) until it is frozen: by `make_env`, by the first build, or explicitly with `world.freeze_scene()`. After that a structural change is an error naming the element, its owner and the node trying to change it. |
| Order and conflicts | Changes apply in construction order, which is deterministic. Adding a name that already exists is an error naming both owners; replacing or removing an element is explicit. |
| Validation at the freeze | Capability checks, camera routing, override and slot-mode checks, name rules (no `/` or `.` in entity, slot-choice and camera names) and alternatives override keys all run on the frozen scene, before any simulator is imported, and the spaces are built from it. So the fail-fast guarantee holds, and an env's spaces are complete when `make_env` returns. |
| No spaces before the freeze | Reading `world.state_space`, an observation space or anything else derived from the scene before the freeze is an error ("the scene is still open; spaces depend on the complete scene"), not a silently partial space. Nodes build their spaces after the freeze, as UniEnv nodes already do lazily. |
| Provenance | Every element records its owner (a node name, or `"base"`); the frozen, recorded scene keeps it, so "where did this camera come from" has an answer in a dataset. |
| Functional worlds | The same: contributions happen at construction, before the functional world is built. |

Runtime edits of scene values (curricula widening a distribution mid-training) are deliberately not part of this: values change through the existing per-environment sampling, state writes and components. They can be added later as validated, versioned edits that take effect at each field's next resample point.

### Feature parity: one ladder for everything a backend can't do natively

Whenever a scene, asset, material, light, sensor or output asks for something a backend doesn't support natively, the core resolves it through the same ladder, from best to worst, and reports which rung was used:

| Rung | Meaning | Examples |
| --- | --- | --- |
| **native** | the backend does it itself | Filament image lighting, MuJoCo `force` sensors |
| **exact** | converted with no loss | repacking separate metallic / roughness textures, gradient background → lat-long texture, color temperature → RGB, coarser segmentation levels derived from a finer ID image, uniform scale baked into geometry |
| **mapped** | an equivalent parameter of the backend's own model | roughness → MuJoCo `shininess`, lux / lumens → a unitless renderer's intensity through the shared exposure, physical gains → per-degree USD drives |
| **baked** | precomputed into a derived artifact the backend can use, cached locally | occlusion map multiplied into the base-color texture, an HDRI reduced to ambient + key light, a texture baked to vertex colors |
| **approximated** | behaves measurably differently; the difference is measured where possible | rect light → spot light, a sensor derived from state instead of native, a deformable remeshed and mapped barycentrically, calibrated material parameters |
| **dropped** | an appearance-only feature left out | normal map on a base-color-only renderer, soft shadows |
| **refused** | non-equivalent physics in ranked candidates; kinematic or constraint losses on any physics path; canonical mismatches, hard adapter constraints, and unknown feature/action combinations | per-environment variation the backend can't express, a kinematic mismatch against the canonical asset, an unsupported joint |

- **Each domain has a rule table** that lists, per feature, which rung each backend capability leads to: lighting (Section 3, "Lighting"), materials (below), asset conversion losses (Section 4), sensors (Section 9), segmentation, deformables (Section 6). A feature without a rule is refused, so gaps are found, not guessed.
- **Every applied rung below native is a `FallbackItem`** with its rung (`category`), the feature, the subject and the action. `exact` and equivalent `mapped` items are reported too, for transparency, but never count against an option. Items are listed in the build report, in each output's metadata and in the support matrix (one cell per backend and feature, showing the rung).
- **Reporting:** applied fallbacks are ledger entries, not warnings. To opt in to a one-time build summary per world, set the `unienv_sim.build` logger to `INFO`. Python warnings are for diagnostic conditions such as schema-version mismatch or a plugin misusing the metadata contract, not applied parity decisions. Invalid arguments raise ordinary validation errors; unsupported capability or placement raises `UnsupportedError` with typed decisions.
- **Ranked alternatives** count distinct subjects affected by a `baked`, `approximated`, or `dropped` decision (one light converted twice is one subject). `native`, `exact`, and equivalent `mapped` decisions do not count; a `refused` decision makes the option ineligible.
- **Opt-in for rungs that change meaning.** A rule whose result means something different (emission baked into albedo, a per-environment value collapsed to one) is off by default and enabled per feature (`bake={"emissive": True}`, an explicit `Alternatives` option), never applied silently.
- **Derived artifacts** (baked textures, HDRI reductions, remeshes, calibrations) are cached in the local asset cache, keyed by their inputs and the target's capabilities.
- **Conformance checks the claims**: exact rules round-trip exactly, mapped rules match analytic cases (grey-card brightness, units), approximations are measured and their error reported (calibration residuals, derived-sensor error).

#### Materials rule table

| Missing channel | Rung | Rule |
| --- | --- | --- |
| separate `metallic_texture` + `roughness_texture` vs packed `metallic_roughness_texture` | exact | repack into the form the renderer reads |
| `occlusion_texture` | baked | multiplied into the base-color texture |
| `metallic` / `roughness` (factors; textures averaged first) | mapped | to the renderer's own model where it has one (MuJoCo classic `specular` / `shininess` / `reflectance`), otherwise dropped |
| `emissive` / `emissive_texture` | dropped by default; baked on opt-in (`bake={"emissive": True}`) | added into base color, so screens and LEDs still look bright |
| `normal_texture` | dropped | its shading depends on lights and view; baking it would freeze one lighting setup and look wrong when lights move |
| `base_color_texture` on a renderer without textures | baked | to vertex colors where supported, otherwise the average color |
| `opacity_texture` / `alpha_mode: mask` | baked | into the base-color texture's alpha where the renderer alpha-tests, otherwise dropped |

Material replacements use the declared channels of the specific renderer variant. For example, `PBRMaterial(occlusion_texture="ao.png", emissive=(.2, .1, 0.), bake={"emissive": True})` explicitly allows a renderer that cannot emit light to represent the glow as albedo. Texture arithmetic is in linear light for color and raw channels for occlusion/alpha/roughness/metallic. Packed-channel conversions are exact only when dimensions agree; differing dimensions are reported as resampled. Bakes are cached by input pixels' file content, material parameters and renderer channels. Per-channel choices appear in `asset_report()` and camera output metadata. Texture-less variants that can draw a constant color but do not expose vertex colors use the linear mean. A variant without an applicable channel or rule reports a drop rather than claiming support.


### Ranked alternatives

Some choices can't be made once for every simulator: an HDRI-lit look needs image-based lighting, a USD robot with MDL materials needs Kit, a Gaussian-splat backdrop needs a splat renderer. Rather than one value plus per-feature fallback rules, the user writes several **complete options**, ranks them, and the core picks one **per consumer** (a renderer variant such as `mujoco.gl`, or a backend role such as `genesis:physics`). The type is generic (`unienv_sim.scene.alternatives`); lighting is its first user, asset sources, materials and scene backdrops follow.

```python
sun = DistantLight("sun", illuminance=8e4, angle=0., cast_shadows=False)
lighting = Alternatives(
    Alternative(100, Lighting(dome=DomeLight(texture="hdri/studio.exr"), lights=()), name="hdri"),
    Alternative(50,  Lighting(background=Background(texture="hdri/studio.exr"), dome=None,
                              lights=[sun, PointLight("fill", power=800, cast_shadows=False)])),
    Alternative(0,   Lighting(lights=[sun], dome=None)),
    overrides={"genesis.raster": 50, "blender": "hdri"},   # optional; use names of installed consumers
)
```

| Step | Rule |
| --- | --- |
| 1. Override | An `overrides` entry for the consumer pins an option (by priority or name). Keys use the asset-source grammar, most specific first: `backend.variant` → `backend:role` → `backend` → `family:role` → `family` → `*`. Unknown keys are an error at `make_world`, listing the valid ones. A pinned option is used even if it needs fallbacks. |
| 2. Native first | Otherwise, the highest-priority option the consumer supports **without any fallback** wins. Options are evaluated lazily from the top, so lower options (e.g. alternative asset files) are never imported once one fits. |
| 3. Least fallback | If every option needs some fallback: `select="fewest_fallbacks"` (default) takes the option with the fewest fallback items, ties broken by priority; `select="priority"` takes the highest priority. The chosen option is then approximated through the fixed fallback table of its kind. |
| Strict | `fallback="strict"` turns step 3 into an error (and rejects a pinned option that needs fallbacks). |
| Meaning, not looks | A fallback item that changes meaning rather than appearance, such as per-environment variation the consumer can't express, is never applied: an option that needs one is ineligible, also when pinned. If no option is eligible, building fails and names each option's blocking items. |
| Report | The choice, its reason and every fallback item are in the build report (`world.render_pipeline.lighting_report()` for lighting) and in each output's metadata, so a dataset records how its frames were lit. The choice depends only on the options and declared capabilities: deterministic, and known before any simulator is imported. |

A plain value is a single option. Priorities must be unique. Each consumer chooses independently: in one world `mujoco.filament` cameras can use the HDRI option while `mujoco.gl` cameras use a background-and-lights option (lighting only affects rendering, and physics and render roles choose separately).

| Kind | Options, for example | "Needs fallback" means | Status |
| --- | --- | --- | --- |
| Lighting | HDRI dome (100), background + lights (50), lights (0) | light types, dome or background support, light count, per-env variation | First implementation |
| Asset sources | USD with MDL (100), URDF + GLB (50), MJCF (0) | canonical consistency and role-specific loss in the import → export report | Implemented. Explicit per-backend keys still win; see [ranked source files](../guides/importing-assets.md#ranked-source-files). |
| Materials | textured PBR (100), scalar PBR (50), base color (0) | material channels the renderer can't draw | Implemented in [asset overrides](../guides/asset-overrides.md#ranked-materials). Native MDL remains an asset-source choice. |
| Scene backdrop | Gaussian splat (100), room mesh (50), HDRI background (0) | splat or mesh support | Implemented in [ranked backdrops](../concepts/scene-description.md#ranked-backdrops); options may be of different kinds |

### Lighting

Lighting is modelled on UsdLux (USD is the main export; Isaac, Blender and Nyx map onto it closely), with each light type its own class so every object only has the fields that apply to it.

| Object | Fields | Units |
| --- | --- | --- |
| `DistantLight` | pose (emits along local −Z), color or `temperature_k`, `illuminance`, `angle` (angular diameter, soft shadows), `cast_shadows` | lux |
| `PointLight` | `power`, `radius` (0 = ideal point) | lumens |
| `SpotLight` | a `PointLight` plus `cone_angle` (half-angle) and `cone_softness` | lumens |
| `RectLight` | `power`, `size` (one-sided, in the local XY plane) | lumens |
| `DiskLight` | `power`, `radius` | lumens |
| `Background` | exactly one of `color`, `gradient` (zenith / horizon / ground) or `texture` (lat-long or cubemap); `rotation`, `intensity`. What camera rays that hit nothing see (a skybox); never lights the scene. | nits per texel |
| `DomeLight` | `texture` (an HDRI; none = uniform sky, i.e. ambient), `color` tint, `intensity`, `rotation`, `visible`, `cast_shadows` (`None` uses renderer behavior; explicit `True`/`False` requests occlusion on/off). Image-based lighting; when visible and no `Background` is set, also the background. | nits per texel |
| `Lighting` | `background`, `dome`, `lights` (names unique), `exposure_ev100` | EV100; saturation luminance 1.2·2^EV nits |

Lumens for local lights keep a light's brightness when its shape or radius changes; a light at infinity has no finite power, so `DistantLight` uses illuminance. Renderers with unitless lights (MuJoCo, MJWarp, Genesis raster and batch) convert through the shared exposure, so a grey card under the same light gives about the same pixel value on every renderer; the conformance kit checks brightness ratios between renderers within a tolerance. The default `Lighting()` is a key light 45° above the horizon plus a dim uniform sky, with reported fallbacks where soft shadows or ambient light are missing. All options' `Value` fields draw per environment on build and reload, never ordinary reset. Full reload builds a new batch; masked reload (on physics backends that support it) updates only selected draws. A split renderer rebuilds its native lighting resources from the retained batch if a selected rig resamples. Draws are keyed by option index and light name, independent of the selected option. `Uniform`/`Normal` pose inputs accept `Pose` or flat xyz/wxyz components; draws normalize the quaternion (this is not uniform sampling over SO(3)).

Each renderer variant declares `LightingCapabilities`. The table records the adapters' current native paths, with MuJoCo 4.0.1, Genesis 1.5.0, gs-madrona 0.0.10 and gs-nyx 0.1.12. No implemented variant claims soft shadows as a general light-size capability.

| Renderer | Direct types | Light capacity | Shadows | Dome | Independent background | Per environment |
| --- | --- | --- | --- | --- | --- | --- |
| MuJoCo classic | distant, point, spot | 7 (+1 slot reserved for ambient) | distant, spot | uniform | color, texture | lights, dome, background |
| MuJoCo Filament | distant, point, spot | 4 (conservative shared limit; more local lights fit) | direct lights; no dome occlusion | uniform, texture | color, texture | lights, dome, background |
| MJWarp | distant, point, spot | no fixed limit | direct lights | uniform | color, texture (shared) | lights, dome |
| Genesis raster | distant, point | 4 in pyrender JIT | hard distant shadows via one shared switch | uniform | color | — |
| Genesis batch (Madrona) | distant, point, spot | no fixed limit | direct lights | — | — | — |
| Genesis Nyx | distant, point, spot | no fixed limit | direct lights; dome occlusion always on | uniform, texture (visible sky) | — | — |
| Isaac Lab RTX (UsdLux) | distant, point, spot, rect, disk | — | — | uniform, texture | dome sky | — |
| Isaac Lab Newton Warp | distant | no fixed limit | no cast shadows | uniform | solid color | lights, dome, background |
| Blender | distant → Sun; point, spot, rect/disk → Area | Cycles; EEVEE direct lights | yes | uniform, texture (World) | independent composited background | yes (serial rows) |

Classic GL uses its native omnidirectional OpenGL light for a point (no point shadow map). Madrona's light tensors and Nyx's environment are scene-wide. Nyx exposes area *shapes* but not their authored extents in the Python SDK, so rect and disk options fall back. Nyx cannot hide its environment or author an independent background without changing its illumination. Filament can draw the two separately. It approximates dome occlusion with screen-space ambient occlusion, not traced environment visibility. `shadow_lights`, `texture_dome_shadows`, and `dome_background_coupled` describe these restrictions without adding parameters to scene specs.

Fallback table, applied only to the option step 3 chose (every row is a reported fallback item):

| Missing natively | Approximation |
| --- | --- |
| `RectLight`, `DiskLight` | a `SpotLight` on the light's normal: 90° cone, cosine falloff, same power |
| `SpotLight` | a `PointLight` with the same intensity on the axis |
| light size (`radius`, `angle`) | the ideal point / distant light (hard shadows) |
| shadows | lights without shadows; a fixed native dome shadow mode is reported if it cannot be toggled |
| more lights than `max_lights` | keep the brightest at the scene's center; drop the rest |
| textured dome | a uniform dome with the map's average irradiance, plus a `DistantLight` toward the map's brightest region with matching color and strength ("ambient + key") |
| background texture | its average color |
| background or dome entirely | dropped (appearance only); a native coupled sky is reported if it cannot be hidden |
| per-environment variation | never approximated: changes meaning, so the option is ineligible |

Fallback item identifiers: `light.distant`, `light.point`, `light.spot`, `light.rect`, `light.disk`, `light.radius`, `light.angle`, `light.shadows`, `light.count`, `dome.texture`, `dome.uniform`, `dome.shadows`, `dome.visibility`, `background.texture`, `background.color`, and `per_env.lights`, `per_env.dome`, `per_env.background` (meaning-changing). Fallbacks are counted per affected subject. The count check reserves a potential HDR key without reading files; materialization ranks concrete lights by luminance-weighted incident lux at the scene origin, with stable authored order for ties. A uniform map has no key. The HDR fallback uses solid-angle-weighted RGB mean and the direction and projected illuminance of the brightest region's excess radiance. Reductions are cached per file revision and layout; rejected options' files are not opened.

Gradients are baked to a linear lat-long texture and color temperature becomes linear RGB; both are reported on the `exact` rung, which ranking does not count as a fallback. Texture input is 2:1 lat-long (+X at the center, +Z at the top) or a 4×3 horizontal cubemap cross. LDR RGB textures are sRGB, Radiance `.hdr` is linear RGBE, and core `.exr` decoding uses the `unienv-sim[hdr]` extra. Sky images never light geometry unless authored as a dome. Classic GL and MJWarp upload exposure-scaled RGB8 skyboxes; Filament's sky uses a linear float cubemap, and its IBL cubemap is normalized into RGB8 with a separate intensity multiplier.

For exposure `EV`, saturation radiance is `S = 1.2 × 2^EV` nits. A grey Lambertian surface of albedo `ρ` under `E` lux has linear pixel value `ρ E / (π S)`, before clamping and display encoding. Isotropic point candela is `lumens / (4π)` and irradiance at distance `r` is `candela / r²` times the angle cosine. A spot divides lumens by the integral of its axis-normalized cosine-power cone; the 90° cosine hemisphere has effective solid angle `π`. A uniform dome of radiance `L` contributes `πL` lux; a background texel contributes `L/S` directly. PBR renderers with their own Lambertian factor receive irradiance over `S` (or physical units and camera EV); the other renderers use the full `1/(πS)` scale. Madrona's softened inverse square differs within roughly 1 cm, and native spot edge profiles differ. The conformance kit checks the 0.5-albedo 1000-lux target in an sRGB center patch (±12 levels out of 255, allowing BRDF differences, quantization, and Nyx noise) and reports measured/analytic and pairwise renderer ratios.

<a id="assets"></a>

### Native backend options

Option groups follow native APIs (`option`, `rigid`, `physx`, `solver`, `cycles`,
etc.). Keys use asset source precedence and merge per field. The `adapter`
group is scoped to the active physics backend, not to its families. Core-owned
settings such as the derived timestep, shared gravity and clone/batch layout
are reserved. Each plugin ships an introspected, versioned schema so the scene
can reject invalid fields before loading simulators. The native adapter
rechecks the requested values at build. Hosting transmits plain option data
and returns effective native values and unapplied sections in the build report.
A recorded scene preserves the authored settings and the observed result. See
[Native Simulator Options](../guides/native-options.md).

## 4. Asset pipeline and conversion

Every format loses something. URDF has no tendons, sites or actuators. MJCF loses PBR maps, at least in Genesis's importer. USD's MDL materials need Kit to bake. So the system keeps its own lightweight **asset IR** and treats files as import and export targets.

### Asset IR (in code, serializable)

- **Kinematic tree**: links, joints (with limits, armature, damping, friction), mimic and coupled joints, tendons, sites / frames (TCPs, cameras, contact pads).
- **Collision filtering**: explicit exclude pairs and named collision groups, generalized on import from the asset's own bitmasks and exclude pairs.
- **Inertia** per link (from the file or recomputed from geometry, flagged as which).
- **Collision**: primitives, convex hulls, decompositions (cached CoACD), SDF optional, plus **sphere approximations** for cuRobo.
- **Visual**: meshes with **glTF metallic-roughness PBR** materials (base color, metallic-roughness, normal, occlusion and emissive maps).
- **Actuators**: type (position / velocity / effort), physical gains, effort and velocity limits, transmission.
- **Provenance**: source file and hash, importer version, and the loss report.

### On-disk interchange

- **Storage format**: **IR JSON** plus the mesh and texture files it references (GLB visuals with glTF PBR materials). It holds everything the IR holds, so it is lossless: no sidecar, and nothing a file format can't express. Converted libraries, the export cache and `Asset.export(..., "ir-json")` use it.
- **USD is the main export format**: UsdPhysics for articulation, joints and collision, UsdPreviewSurface for materials, for Isaac, Newton, Omniverse and exchange with other tools; Genesis imports it natively too. What USD can't express (tendons, explicit joint couplings, actuator gains, MuJoCo-specific solver parameters) is listed in the export's loss report.
- **Generated per backend**: MJCF through `mjSpec` for MuJoCo (no XML string templating, with material layers `orm`, `normal`, `emissive` for the Filament renderer; MuJoCo reads USD only through an experimental plugin), URDF + GLB for Genesis, PyRoki and cuRobo, USD as is for Isaac.
- Converted outputs live in a **content-addressed cache** keyed by (IR hash, exporter, exporter version).

### One asset class: IR plus structured overrides

Importers read every format into the same IR: MJCF (through MuJoCo's own `MjSpec` loader, so defaults and includes resolve exactly as in MuJoCo), URDF, USD and glTF. USD is only what we *write* when we store or exchange assets; any format works as input.

On top of the imported IR, every property can be patched with structured Python objects, like Genesis's surface objects: `AssetOverrides(links={"re:finger_.*": LinkOverride(friction=1.2, material=MaterialOverride(roughness=0.3))}, joints={...}, actuators={...}, geoms={...}, add_frames=[...])`. Targets are addressed by name or `re:` regex; a key matching nothing is a warning (a likely typo). Physical properties on a path declared in `PhysicsCapabilities.per_env_overrides` may be distributions; the adapter applies each draw to its environment at the spec’s `resample_on` time. Undeclared distribution paths fail in `make_world`. Structural changes (geometry, frames) are static asset overrides. Overrides, the IR itself and `Asset` all serialize to and from JSON, so a SceneSpec with its assets and overrides is one JSON document plus the files it references. `RobotSpec` and `ObjectSpec` take `overrides=`.

So there is one uniform asset class: **`Asset` = the IR imported from any format + overrides**, handed to each backend through lazy per-role handles.

Exporting is first-class too, not only an internal step for backends: `asset.export(target, out_dir)` writes an asset as MJCF (through `mjSpec`), URDF + GLB, USD, glTF, or `ir-json` (lossless: the IR as JSON plus its files), and `export_scene(scene, target, out_dir, env_id=0)` writes a whole scene as one file a tool opens directly, e.g. one MJCF for MuJoCo's viewer or a USD stage for Isaac Sim / Omniverse / Blender (URDF has no scenes, so it gets one URDF per entity plus a placement manifest). Every export returns its loss report and diagnostics.

### Asset sources: one file, or one per backend

An asset can be given as a single file, or as a mapping from backend to file. In the mapping form, user-supplied files are **hand-tuned overrides of the generated exports**, used as they are, while one source stays **canonical**: the asset IR is built from it, and it defines the canonical joint and body order, the kinematics that generic nodes, render sync and the IK solvers rely on, and the state space every backend must agree with.

```python
Asset.load("robots/marvin.usd")                               # one source: IR + generated export per backend and role

Asset.load({
    "*":             "robots/marvin.xml",                      # canonical by default; fallback for unlisted backends
    "mjx":           "robots/marvin_mjx.xml",                  # tuned for MJX (fewer contacts, simpler meshes)
    "genesis":       "robots/marvin.urdf",
    "isaaclab":      "robots/marvin.usd",
    "blender:render": "robots/marvin_hero.glb",                # role-specific: a high-detail visual model
}, canonical="*")
```

| Rule | Behavior |
| --- | --- |
| Keys | A registered backend name (`"genesis"`), a backend family declared by plugins (`"mujoco"` covers `mujoco`, `mjx`, `mjwarp`), either with a role suffix (`"genesis:physics"`, `"blender:render"`), or `"*"` / `"*:render"` as fallbacks. An unknown key is an error listing the installed backends, so a typo (`"isaac"` for `"isaaclab"`) can't silently fall through to the fallback. |
| Lookup order | `backend:role` → `backend` → `family:role` → `family` → `*:role` → `*` → generated export from the IR. |
| Canonical source | `canonical=` names the key the IR is built from; it defaults to `"*"`, and a mapping without `"*"` must name one. Backends with no entry get a generated export from the IR, as with a single file. |
| Format | A supplied file must be in a format the backend accepts (its declared asset inputs); otherwise it is converted, with a loss report, as any source would be. |
| Consistency check | Every supplied file is checked against the canonical IR when loaded: joint and body names (or an explicit `joint_map` / `body_map` when the files name them differently), tree structure, forward kinematics at random configurations, joint limits, and, for physics files, inertia within tolerance. A mismatch is an error by default; `strict=False` downgrades it to a warning recorded in the support matrix, for files that knowingly differ (e.g. a simplified collision model). |
| Per-role exports | Supplied files are used verbatim; the per-role stripping (no visuals in physics exports, no collision in render exports) applies only to generated exports. To get it for a hand-tuned model, supply role-specific files. |
| Provenance | Each backend's resolved file, and whether it was supplied or generated, is recorded with the asset and in state metadata, so a dataset says which model produced it. |

> **Why not let every file be its own truth?** If the Genesis URDF and the Isaac USD disagreed on a joint name, an axis or a link length, states recorded on one couldn't be replayed on the other, and the IK solvers would control a robot that isn't the one simulated. One canonical source plus checked overrides gives you per-backend tuning without that.

### Which file each backend gets, when generated

✅ preserves PBR · 🟡 partial · ❌ loses it — PBR findings are from reading Genesis 1.5's and MuJoCo 4.0's importers on 2026-12-06.

| Backend | Exported as | Materials | Notes |
| --- | --- | --- | --- |
| MuJoCo CPU / MJX / MJWarp | MJCF via `mjSpec` (OBJ / STL meshes + PNG texture layers) | ✅ Filament: full layers | MJWarp's batch renderer uses base color plus one texture (Phong shading), so it ignores the other layers. |
| Genesis | **URDF + GLB visuals** (or USD PreviewSurface) | ✅ full (rasterizer) | Genesis's MJCF importer keeps base color only, so never hand Genesis an MJCF when looks matter. Nyx still uses only scalar roughness / metallic. |
| Isaac Lab (PhysX / Newton) | USD (UsdPhysics + UsdPreviewSurface; native MDL on RTX) | RTX: base color, metallic/roughness scalars, emissive, tangent normals and opacity mask; Warp: base color | Scalar joint dynamics map to native DOFs. Newton/MJWarp approximates restitution and internal floating joints but refuses physical joint speed caps. PhysX approximates fixed-tendon limits or a slack rest interval and refuses their combination. |
| Blender | glTF / GLB, or USD import | 🟡 Principled BSDF; AO not shaded by the stock importers | Kinematic only: driven by poses from a physics world. |
| PyRoki / cuRobo | URDF (+ sphere YAML for cuRobo) | ❌ not needed | Generated from the same IR, so kinematics match the simulator by construction. |

> **Loss report.** Every export returns what it dropped or approximated, for example "tendon `finger_coupling` → mimic joint (linear approximation)" or "occlusion map not used by Nyx". The report is stored with the asset, shown at build time when the active backend drops something the task depends on, and checked in CI.

#### Asset-conversion rule table

The `LossEntry.feature` vocabulary is distinct from the `Diagnostic.code` vocabulary. The human-readable `action` on legacy entries remains compatible; the `category` is the ladder rung. The current policy is in `assets/loss_policy.py`. Features shared between cases (for example `inertia`) distinguish an approximation from a complete omission.

| Rung | Conversion rules |
| --- | --- |
| native | Verbatim native sources do not incur a conversion item. Their IR is still checked against the canonical source. |
| exact | Fixed URDF pivot offsets and their auxiliary body (`joint_pivot`, `body`); discard alpha bytes that an opaque material never used (`texture_alpha_unused`); lossless repacking into the shared ORM slot (`texture_orm_packing`, with resampling reported separately). Render-only joint/frame projections are exact because the renderer uses the canonical poses, not an exported solver tree. Exact encodings do not waive a physical mismatch. |
| approximated | Restitution to the MuJoCo damping model (`restitution`). |
