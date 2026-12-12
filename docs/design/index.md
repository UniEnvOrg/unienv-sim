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

3. **Portable control by default, native control by request**

    End-effector control uses bounded portable IK by default (mink for one environment, PyRoki for batches), for both absolute and delta actions. Genesis and the Isaac family also offer `solver="native"`; those implementations follow the same action contract.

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
| mapped | Portable restitution to direct MuJoCo `solref` at the physics substep and stiff `solimp` (`restitution`); the MJX-JAX float32 solve is `approximated`. |
| baked | glTF emission factor into a MuJoCo **emissive** layer (`texture_emissive_layer`). This preserves the kind of lighting term; it is not the optional bake into albedo. |
| approximated | Collision and inertia derivation (`derived_collision`, `derived_inertia`), target convexification (`mesh_collision`, `usd_collision_approximation`), altered inertia and limit approximations, Isaac Lab Newton restitution via contact damping (`restitution`), welded-island collision suppression, omitted tuning parameters (see `APPROXIMATED_OMISSIONS` in the rule table for the full list), articulation membership, tendon-actuator reduction on the same constraint manifold, tessellation and unbounded-plane truncation, plus appearance approximations (UVs, texture resolution, USD display color, visual proxies, etc.). Accepted physical approximations are reported for a directly selected source and refused in ranked candidates. Explicit loose-mesh authoring options define the canonical shape rather than a downstream substitution. |
| dropped | Appearance-only omissions: material bindings/shaders, MDL, texture roles, base or display colors, shading details, cameras and lighting. Physics-only target roles don't count appearance losses. |
| refused | Non-equivalent physics in ranked candidates; kinematic or constraint losses on any physics path; canonical mismatches, hard adapter constraints, and unknown or undeclared feature/action combinations. Pins do not bypass a refusal. Offline exports may still produce the portable subset with a loss report. |


### Compiling per role

A backend receives a lazy `Assets` handle per role rather than finished files. Asking it for something (`physics_assets["arm"].file("urdf")`, `visual_assets["mug"].meshes()`, `visual_assets["arm"].proxy()`) triggers that export on first access, through the cache. So a backend used only for physics that never touches its visual assets never pays for them, and the split below happens by itself. A backend used in both roles can also ask for one combined export.

| Role | Exported | Left out | What it saves |
| --- | --- | --- | --- |
| **Physics** | Kinematic tree, joints and limits, inertia, collision geometry (primitives, hulls, cached convex decompositions), actuators, sites, deformable rest meshes | Visual meshes, textures, materials, environment maps, splats | Texture decoding and upload, visual mesh buffers on the GPU, and a smaller model to compile and keep on the GPU (Genesis, for example, then loads no visual meshes) |
| **Render** | Kinematic tree (to place links from poses), visual meshes, PBR materials, environment maps, Gaussian splats, deformable surface meshes | Collision geometry, convex decomposition, inertia, actuators | CoACD decomposition and collision processing, which only physics needs |

A physics-only backend that wants visuals for its own debug viewer asks for `proxy()`: decimated, untextured meshes, cheap to load. The cache key includes what was asked for, so each export of an asset is cached separately and built at most once.

### Versioned asset packages (our asset library's standard)

The monorepo's `packages/unienv-sim-assets` owns the versioned asset library and its `hf` and `local` resolver plugins. Core reads `manifest.json` (canonical and per-backend sources, licences, optional package and composition metadata) and delegates URI resolution; it does not download packages. The library keeps authoring metadata in `package.toml` and uses `package.lock.json` for file hashes, pinned external revisions and part refs, and a content digest. Sources include hand-authored backend files where useful; generated IR and simulator exports are not distributed.

Package IDs are relative to `library/`: `robots/parts/{arms,eefs,mounts,bases}/<id>` for robot parts, and the flat `robots/assembled/<id>` for assemblies. Versions are `major.minor.revision`, separate from the manifest schema:

| Bump | Kinematics | Collision shape | Visual shape | Dynamics |
| --- | --- | --- | --- | --- |
| **Revision** `x.y.Z` | Unchanged | Same ordered elements per link, each within tolerance | Same ordered elements per link, each within tolerance; materials and textures may change | Each scalar changes by at most 5% relative to its previous value; zero stays zero |
| **Minor** `x.Y.0` | Unchanged | Each link's collision union within tolerance; elements may be split or merged | Unrestricted | Unrestricted |
| **Major** `X.0.0` | Unrestricted | Unrestricted | Unrestricted | Unrestricted |

Kinematics covers joint and link names, the tree, joint types, axes, position limits and FK within floating-point tolerance. The shape tolerance is a two-sided Hausdorff distance of **max(1 cm, 2% of the link's size)** and a volume change of at most **5%**. These rules also apply to backend variants. A revision preserves visual element IDs; a minor can change them while retaining link IDs. Replay checks the actual state layout, not the package's version number.

Before human validation, assets start at `0.1.0`. In `0.x`, a breaking change
increments the minor and other changes that need a bump increment the patch.
Promotion to `1.0.0` is explicit and requires the user's approval.

#### Resolve, lock and work offline

- `Asset.load("hf://unienv-sim-assets/robots/parts/arms/fr3@^0.1")` illustrates a Hub selector: `0.1` selects a `0.1.x` release, `^0.1.2` selects `0.1.x` at or above `0.1.2`, and `0.1.2` selects an exact version. On stable versions, `^1.2` still selects `1.x` at or above `1.2`. A short selector such as `robots/parts/arms/fr3@^0.1` is accepted by `unienv_sim_assets.load`; it searches the public repo, then the non-commercial repo if allowed, then local roots. `local://<id>@<spec>` reads the configured roots in `UNIENV_SIM_ASSETS_LOCAL` (or `library/`) in place.
- `unienv_sim_assets.lock(refs)` resolves selectors from the index and release sidecars without fetching archives. Hub refs include the exact version and `#sha256:<digest>`; local refs get an exact version but no digest pin. Ranges skip yanked versions; exact pins may still resolve them. `UNIENV_SIM_ASSETS_POLICY=public-only` also checks the parts of an assembly. Non-commercial gated downloads require accepting the repo's terms and setting `HF_TOKEN`.
- `resolve` verifies archive and file SHA-256 hashes, including pinned external files, before atomically installing the extracted version under `<cache>/packages/<repo>/<id>/<version>/`. It removes the downloaded archives. Online, a damaged cache entry can be repaired; offline, `resolve(..., offline=True)` (or `HF_HUB_OFFLINE=1`) uses only complete cached Hub versions and fails if the required package is unavailable. Explicit `local://` refs still work offline. `resolve(..., strict=True)` also hashes the cached files on reuse.

#### Package provenance

`build_report()["assets_provenance"]` records one row per consumer and entity, with `ref`, `id`, `version`, `digest`, `tier`, `licenses` and `attribution` where available. A directory loaded by path reads licence and attribution declarations from `package.toml`, or from `package.json` if TOML is absent, without verifying a package identity. A composite's `parts` map gives the same evidence for each part. Hub refs preserve the verified identity; local digests describe the files used and do not pin replay. Recordings retain the build report. `export_lerobot` collects licences and attribution into `meta/info.json` and the dataset card, with `non_commercial: true` if an asset or part is non-commercial. For older episodes it uses licence evidence in the saved scene, without resolving live packages. See [Recording and replay](../guides/recording.md).

### Composed robots

`Asset.compose(Composition(...), name=...)` makes one entity from a tree of parts. Each part owns its sources and a `PartInterface`. An assembly manifest can reference a JSON recipe instead of supplying a canonical model file.

| Role | Required interface | May attach to |
| --- | --- | --- |
| Arm | Root link and `flange` or `flange_<side>` | Root, base `mount*`, or mount `child*` |
| End effector (`eef`) | `mount` and `tcp` | Root, arm `flange*`, or mount `child*` |
| Mount | `parent` and `child` or `child_<name>` | Root, arm `flange*`, base `mount*`, or mount `child*` |
| Base | `mount` or `mount_<name>` | Root only |

The canonical graft preserves the root's native origin, prefixes mounted part names, adds one fixed joint per mount, and merges keyframes and collision filtering. Colliders welded across a part boundary share one rigid island and do not collide with each other. An EEF can be the root without a synthetic arm: its `mount` and `tcp` stay exposed and `RobotSpec.base_pose` and `fixed_base` place it like any other root asset. For driven pose control, the [`floating_6dof` mount](../guides/eef-control.md#a-gripper-without-an-arm) has a fixed world root, three position-driven slides and three position-driven local rotations. Its near-massless moving links have small positive inertia, no visuals or colliders, and no mocap weld. Mount the EEF at the last link's `child` frame.

| Consumer | Realization, in order |
| --- | --- |
| MuJoCo, MJWarp, MJX | Supplied composed MJCF; otherwise native parts attached in memory with `MjSpec.attach` when applicable; otherwise one MJCF generated from the graft. |
| Isaac Kit PhysX, Newton, OvPhysX | Supplied composed USD; otherwise an anonymous stage referencing part USDs under mount Xforms, with fixed joints, one articulation root (on the base prim for OvPhysX), and filters from the graft; otherwise one USD generated from the graft. |
| Genesis | One URDF + GLB from the graft, with the usual export loss report. |
| Renderers | Graft the role-selected visual sources and use the normal render export path. |

MuJoCo-family and Isaac native realizations are read back and checked at build time against the graft's kinematics, collision eligibility and other native model data. A strict mismatch raises `CompositionMismatch`; `strict=False` reports a warning. If a generated physics graft cannot preserve a selected part's native semantics, the backend refuses with `asset.composition.inexact_graft`. Recordings keep the recipe and part refs: replay uses the recorded recipe and warns about drift when the rebuilt state layout is compatible.

### Loose meshes as assets

A single mesh file is an asset too: `Asset.load("mug.obj")` builds a one-link rigid object from it.

| Format | Handling |
| --- | --- |
| OBJ (+ MTL) | MTL diffuse color and texture → base color (exact); Phong specular exponent → roughness (mapped); the PBR extension keys some exporters write (roughness, metallic and their maps) read exactly; groups and objects become visuals of one link |
| STL (ASCII / binary) | geometry only; color from options or default |
| PLY | triangle meshes with vertex colors; a PLY holding Gaussian splats is refused here with a pointer to `SplatSpec` |
| DAE (COLLADA), OFF | through the same mesh library the other importers use |
| FBX and other closed formats | not natively (no permissively licensed parser); optionally converted through the hosted Blender backend |

What a loose mesh lacks comes from options, which are part of the asset (serialized, and part of the cache key):

```python
Asset.load("mug.obj", mesh=MeshImport(
    up="z",                      # OBJ / STL have no up-axis convention (glTF is Y-up by spec)
    unit=0.001,                  # files are unitless; e.g. millimetres
    collision="convex_hull",     # or "convex_decomposition" (CoACD), "primitive_fit", "mesh" (static only), "none"
    density=800.0,               # or mass=0.3; inertia from the mesh volume
))
```

Derived collision is an approximated rung of the parity ladder and is reported; convex decompositions are cached like every derived artifact. Inertia comes from the closed mesh volume; a mesh that isn't watertight gets a diagnostic and falls back to its convex hull, never a silently wrong inertia. The corpus covers these formats (YCB and Google Scanned Objects are OBJ / GLB) with the same round-trip and parity checks. Corpus discovery deliberately does not treat every robot side mesh as an independent asset: add a source with explicit patterns, for example `--source gso-mesh=/path/to/mujoco_scanned_objects --pattern 'gso-mesh=models/Perricone_MD_Neuropeptide_Facial_Conformer/model.obj'`. The default density is 1000 kg/m³; `primitive_fit` uses a bounding box. If neither the surface nor its hull encloses volume (for example, a plane), no inertia is inferred and the scene must use a fixed object. Use explicit `up` and `unit` for DAE as well; the mesh importer does not automatically apply COLLADA asset metadata. FBX files must first be converted to GLB or OBJ in Blender.

### Derived asset cache

Installed source packages and derived IR and exports share the OS cache root (`~/.cache/unienv_sim` on Linux, honoring `XDG_CACHE_HOME`, or the path set by `UNIENV_SIM_CACHE`). Export keys include source content, converter, options and simulator version. Entries unused for 30 days expire by default; `UNIENV_SIM_CACHE_MAX_AGE_DAYS` changes that limit (`0` disables expiry). `python -m unienv_sim assets warm <package> --backends ...` prebuilds backend artifacts; `python -m unienv_sim assets prune --max-size ...` evicts the least recently used complete cache entries, including installed source packages.

### Robustness: diagnostics and the asset corpus

Importers must survive the assets people actually publish. Two mechanisms:

- **Diagnostics like a compiler's.** Every importer reports structured `Diagnostic`s: severity (`info`, `warning`, `error`), a stable code (`URDF_MISSING_INERTIAL`, `MESH_NOT_FOUND`, `JOINT_LIMIT_INVERTED`, `UNSUPPORTED_ELEMENT`, ...), the file, line and element path, and a hint. They print like `arm.urdf:42: warning [URDF_MISSING_INERTIAL] link has no <inertial>; mass computed from collision geometry (robot/link[@name='hand']) -- add an <inertial> block`. Recoverable problems become warnings with a stated fallback; parsers keep going to report as much as possible at once, and unrecoverable problems raise an `AssetError` carrying every diagnostic gathered, never a bare traceback.
- **The asset corpus.** `run_corpus` takes collections of published assets (MuJoCo Menagerie, `robot_descriptions`, Google Scanned Objects, YCB, ...; 1000-2000 files) and runs each, isolated in its own process, through import → IR validation (connected tree, unique names, valid inertia, ordered limits, referenced files exist) → export to every target → re-import and comparison with the first IR → optionally loading into each installed backend. The report groups outcomes by stage and diagnostic code and compares with a previous run, so an importer change is judged by "what newly fails / newly passes" on the same corpus. It is the regression gate for importer and exporter changes.

### Asset parity checks (run per asset × target)

1. **Kinematics**: forward kinematics of every frame at N random joint configurations, compared between the IR and each loaded backend. Tolerance about 1e-5 m and 1e-5 rad.
2. **Inertia**: per-link mass, center of mass and inertia tensor as the backend reports them after loading.
3. **Limits and actuators**: joint ranges, and a step response of each position actuator compared against the IR's physical gains.
4. **Collision**: hull volume and signed-distance samples within tolerance; self-collision pairs excluded the same way.
5. **Visual** (optional): a reference render's silhouette and mean color per material.

<a id="state"></a>

## 5. Unified state

State is a **nested dictionary keyed by entity name, then field**, with batched arrays at the leaves. It is described by a UniEnv `DictSpace` the World publishes after it builds the scene (`world.state_space`), so its structure, shapes and meaning are explicit and checkable.

```python
state = {
    "arm":   {"root_pose": (N, 7), "root_twist": (N, 6),           # position + wxyz, world frame
              "joint_pos": (N, J), "joint_vel": (N, J),            # canonical order from the asset IR
              "actuator_target_pos": (N, A),                          # L1, canonical actuator order
              "body_pose": (N, B, 7)},                             # optional field
    "mug":   {"root_pose": (N, 7), "root_twist": (N, 6)},
    "cloth": {"vertex_pos": (N, V, 3), "vertex_vel": (N, V, 3)},   # Section 6
    "water": {"pos": (N, P, 3), "vel": (N, P, 3), "active": (N, P)},
    "_native": {"genesis": {...}},                                 # L2: same backend only
}
world.write_state({"mug": {"root_pose": pose}}, mask)                  # partial writes are subtrees
```

### Writing state: teleporting anything, per environment

`write_state(fields, mask)` applies immediately to the selected environments, on every backend:

- **Free objects and floating-base robots**: `root_pose`, `root_twist`, `joint_pos`, `joint_vel`.
- **Fixed objects and fixed-base robots** (`fixed=True`, `fixed_base=True`): `root_pose` is writable too, so a table, a shelf or a robot base can be moved mid-episode, differently in each environment. Collisions follow the new pose, and attached links move with it. "Fixed" means the simulator never moves it, not that the program can't: its `root_twist` is always zero, and writing a nonzero twist is an error. Backends implement it natively (MuJoCo and MJWarp as mocap bodies, Genesis by setting the fixed entity's pose, Isaac through its root-state writes); the conformance kit checks it by moving a fixed box in one environment only and dropping an object onto both positions.
- **Slots**: the active object like any entity; changing `choice` follows the slot's mode (Section 3).

Cameras and lights are not state; they move through the render pipeline (Section 9, runtime camera and light control).

### Why a nested dictionary

- A scene's state is exactly its entities: no fixed record with empty slots. Optional fields (`body_pose`, particles) exist only where a backend can fill them.
- Partial reads and writes are subtrees.
- UniEnv's spaces and metadata, replay buffers, transformations and remote execution already work on nested dictionaries, and so does JAX (a pytree), which the MJX functional world needs.

### Where the nesting stops

At the **field**. Joints, bodies, vertices and particles are arrays in canonical order, with their names in the space metadata (`names=[...]`), never `{"panda_joint1": 0.3, ...}`. RoboVerse's per-joint dictionary state is, by their own docs, "extremely slow"; arrays at the leaves keep state batched and fast on GPU.

### Levels

Which parts of the dictionary travel between backends:

| Level | Contents | Crosses backends? | Used for |
| --- | --- | --- | --- |
| **L0 kinematic** | Per entity: root pose and twist; joint positions and velocities; deformable vertex positions and velocities; particle positions, velocities and the active mask. | ✅ yes, exactly | Replay to another backend, rendering in Blender, visualization, dataset storage. |
| **L1 actuation** | L0 plus actuator targets, gripper latches and controller internal state (e.g. IK warm start). | ✅ yes | Resuming control mid-episode on another backend. |
| **L2 native** | Everything under `_native.<backend>`: integration state (e.g. MuJoCo warm starts and activations), runtime parameters and core controller state. | ❌ no, matching backend and compiled model only | Native replay; exact restore where verified, approximate otherwise. |

### Joint widths and slots

- **Joints follow MuJoCo's generalized coordinates**: `joint_pos` is (N, nq), `joint_vel` is (N, nv). Revolute, continuous and prismatic joints take 1 / 1, spherical joints 4 (quaternion wxyz) / 3, floating joints inside an articulation 7 / 6. The space metadata carries `joint_names` and `joint_slices` (name -> q start, q length, v start, v length). A floating base is `root_pose` / `root_twist`, not a joint.
- **Targets are per actuator**: `actuator_target_pos` / `actuator_target_vel` / `actuator_effort` are (N, A), with actuator names and their joints in the metadata.
- **Slots**: if all choices share one layout (e.g. rigid objects), the slot is one entity with the active choice's fields plus `choice`. Otherwise each choice is its own entity `"<slot>.<choice>"` with an `active` mask, and the slot entity holds only `choice` and the active choice's root pose and twist.

### The compatibility rule

A state recorded on backend A can be written to backend B when, ignoring `_native` and fields marked optional, **every key A's state carries exists in B's `state_space` with the same shape and metadata** (names, units, frame, rotation). It is a space comparison, checked before anything is written: a mismatch is reported key by key ("`arm.joint_pos`: 22 joints on A, 20 on B"), never guessed. Optional fields that B fills but A lacks are recomputed by B (e.g. `body_pose` from the joint state).

<a id="deform"></a>

## 6. Deformables and particles

The simulators model deformable materials in very different ways: MuJoCo flex, Genesis PBD / FEM / MPM / SPH, PhysX FEM and surface deformables, Newton VBD and MPM. The design shares the **description** and the **transferable state**, and accepts that the **dynamics** will differ, measuring the difference through calibration.

### DeformableSpec

| Part | Shared definition |
| --- | --- |
| Representation | `rod` (1D: cables, ropes), `cloth` (triangle mesh), `volume` (tetrahedral mesh: soft objects, sponges), `particles` (liquid, granular, snow, elastoplastic). |
| Geometry | The rest mesh is generated **once** in the asset pipeline and cached: deterministic triangulation or tetrahedralization, or a particle sampling with a fixed seed and a fixed maximum count. Every capable backend uses that same topology, so vertex and particle state transfers exactly. A backend that has to remesh maps through barycentric coordinates and records the approximation in the loss report. MuJoCo and MJWarp use explicit flex connectivity. Genesis uses canonical PBD cloth and tetrahedral FEM without remeshing for supplied cloth/volume topology. Rods are mapped barycentrically to a solid FEM sweep. |
| Material | Physical parameters in SI units: density and damping; Young's modulus and Poisson ratio for rods and volumes; stretch, shear and bend stiffness and thickness for cloth; viscosity and surface tension for liquids; friction angle and cohesion for granular media. Plus per-backend override sections, as for rigid physics. |
| Coupling | Attachments (`vertex_ids → link`, e.g. a cloth corner pinned to a gripper), self-collision on or off, friction against rigid bodies, two-way or one-way coupling. |
| State | Meshes: `vertex_pos`, `vertex_vel` (N, V, 3). Particles: `pos`, `vel` (N, P, 3) and `active` (N, P), a mask so the particle count can vary across envs within a fixed capacity. Solver internals (MPM grids, deformation gradients, plastic strain) go to `_native`. |

The rest asset is a versioned NPZ: `vertices` in asset-local metres, `elements` (zero-based segments,
triangles or tetrahedra), and `faces` (oriented surface triangles). `Rod`, `ClothGrid`, `VolumeGrid`, and
`ParticleBlock` are serializable procedural sources. A source may instead be an authored NPZ or OBJ/GLB/USD
surface. Surface-to-volume conversion preserves the boundary for a closed star-shaped surface; for other
volumes supply explicit tets. The cache is keyed by source content, representation and generation settings.
`rest_geometry(handle.ir, spec.representation)` (or `world.rest_geometry(entity)`) returns immutable arrays;
backends must not regenerate or compact the canonical state axis. State compatibility also checks the rest geometry signature, not just the array shape.

The core writes posed rest positions and zero velocities on build and reset through `write_state`. For
particles `particle_kind` selects the solver material family; slots `[0, initial_particles)` are active at
reset (default: the source sample count), and `max_particles` is the fixed capacity. `active` writes must not
renumber slots. Attachments preserve the initial vertex offset in a named rigid object's or robot's link
frame; those positions are constrained while the attachment is active. Backends separately declare which
representations support attachments, self-collision or one-way coupling. No backend may silently substitute
a different particle family or ignore an unavailable coupling mode.

Deformable parity follows the [feature-parity ladder](#feature-parity-one-ladder-for-everything-a-backend-cant-do-natively):

| Category | Rule |
| --- | --- |
| Native | Native contacts, self-collision, and solver constraints where declared. |
| Exact | Canonical topology, IDs and world-frame state transfer without remeshing. Exact state does not imply matching dynamics. |
| Mapped | Unit-preserving material mappings, e.g. converting integrated isotropic membrane stiffness to a Young modulus and thickness. |
| Baked | A procedural or authored source is converted once to the portable rest asset, not regenerated by the solver. |
| Approximated | Barycentric remeshing must include the mapping and a loss entry. Near-inextensible flex rods and fitted native parameters are listed in `world.build_report()`; calibration includes residuals. |
| Refused | Undeclared solver families, render surfaces or coupling modes; unsupported material combinations name the unmet constraint. |

### Towel fold

The collection's `benchmark_towel_fold.py` tests an **unpinned** grasp. Two
floating parallel jaws close on the 20 mm overhang of a 200 × 100 mm towel,
turn through half a circle, open and withdraw. Only jaw poses and twists are
prescribed. All three solvers get the same trajectory, 17 × 9 grid, 2 mm
material thickness, 8 mm contact thickness and self-collision request. A
7.8 mm closed gap compresses the collision envelope slightly. Start with the
lower jaw just clear of the towel: even a small initial overlap can eject the
hem in VBD. Material `contact_thickness` sets the full layer spacing while
keeping areal mass unchanged. MuJoCo uses half of it as flex radius, Genesis
uses it as PBD particle diameter, and Newton uses the full spacing for
self-contact but half for rigid contact.

The frames use MuJoCo GL, Newton with OVRTX and Genesis raster. GL draws
only the 2 mm material thickness, so the larger collision spacing leaves a
visible gap between layers. OVRTX and Genesis draw a two-sided sheet.
For Newton without OVRTX, pass `--newton-renderer warp`. Warp sees both
sides but shades the back with the original triangle normal, making the
folded panel appear dark under overhead lighting.

From `packages/unienv-sim-collection/examples`, run
`python benchmark_towel_fold.py mujoco --envs 2 --out results` (replace
`mujoco` with `isaaclab-newton` or `genesis` in the corresponding environment).
The following is a single 1.32 s run per backend at 2 ms steps. The first three
distance metrics are means across two rows. The penetration and speed columns
report the worse row. Throughput includes scripting and synchronized state
reads, excludes rendering and the first five steps, and varies with shared GPU
load. These are not engine-only speed measurements.

| Backend / raw rows | Held and folded | Peak slip (mm) | Lift (mm) | Fold RMSE (mm) | Penetration (mm) | Peak speed (m/s) | Env-steps/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [MuJoCo 4.1 flex, CPU](data/towel-fold/mujoco.json) | 2/2 | 14.38 | 89.96 | 10.34 | 0.0099 | 0.70 | 62.1 |
| [Isaac Lab 3.0 / Newton 1.6.1 VBD, CUDA](data/towel-fold/isaaclab-newton.json) | 2/2 | 7.64 | 88.74 | 11.15 | 0.0026 | 1.92 | 113.0 |
| [Genesis 1.5 PBD, CUDA](data/towel-fold/genesis.json) | 0/2 | 155.37 | 4.51 | 79.94 | no overlap | 0.59 | 299.2 |

- **Hold** is a geometric check, not a force reading. Peak RMS displacement
  of the nine hem vertices from the jaw centreline targets must stay below
  half the jaw depth (17 mm) from pinch to placement. Lift compares their
  mean height at the top of the arc to the height at pinch.
- **Fold** uses the vertex RMSE from an ideal reflected half fold. `TowelFoldTask`
  requires less than 15 mm error, the lifted half above the other on average,
  and RMS speed below 0.05 m/s after release. All runs had finite state and
  stayed below the benchmark's 5 m/s peak-speed instability threshold.
- **Penetration** is the maximum shortfall from the 8 mm target vertical gap
  sampled at upper-panel vertices over lower-panel triangles, not a continuous
  intersection test. No overlap is `null`, not a perfect zero.

![Pinch, lift, placement and release in the three solvers](data/towel-fold/comparison.png)

The first two rows fold despite visible edge misalignment. Genesis loses
its grip during the lift: the legacy coupler transfers normal load, not
cloth–rigid tangential friction. Increasing PBD particle friction cannot
substitute for that missing interaction. No run uses IPC or switches to an
attachment on a missed grasp.

### Calibration: the same material won't behave the same

Physical parameters map only roughly onto PBD compliance, VBD stiffness or flex parameters, so a shared material needs a calibration step. A small suite of standard tests runs on a reference backend; each other backend's native parameters are fitted to match, stored as that material's **calibrated override**, and the remaining error is reported with it:

- **Cloth**: sag of a square sheet hanging from two corners; drape over a sphere.
- **Rods**: cantilever deflection under gravity.
- **Volumes**: compression of a cube under a known load; bounce of a dropped soft ball.
- **Particles**: dam-break front position over time (liquids); angle of repose of a poured pile (granular).

### Components and generic nodes

- The `Deformables` and `Particles` components read and write the state above. See the generated support matrix for declared implementations; MuJoCo and MJWarp support rods, cloth and volume through flex, not particles.
- `PointCloudNode` exposes canonical points and the optional particle activity mask. `DeformableKeypointsNode` selects stable IDs; `export_deformable_mesh` writes an OBJ from one environment.
- The viewer, MuJoCo GL/Filament, MJWarp ray tracing, and Blender consume `vertex_pos`. The viewer can show particles as points; Blender can reconstruct an approximate liquid isosurface from canonical active particles or draw non-liquid particles as visual spheres. Genesis raster and Nyx also declare deformable surfaces; Genesis Madrona does not.

The calibration CLI (`scripts/calibrate_deformables.py`) fits native overrides to fixed-time traces and writes a cached report with pre- and post-fit relative RMSE per channel. Volume fits also report held-out loads or release heights; `CalibrationResult.apply()` rejects any channel over the default 10% gate unless the caller explicitly accepts the approximation. MuJoCo is the reference for cloth and rods; Genesis is the reference for volume and particle cases; see its [reference measurements](genesis-deformables.md). No fit changes authored SI parameters or claims overall solver equivalence.

<a id="obs"></a>

## 7. Observations

Observations come from **generic nodes** (joint state, poses) and **components** (cameras, contacts, other sensors) whose keys, shapes and metadata are identical on every backend that implements them, and that match the real-robot adaptors (tianji, wuji, ZED), so policies move between sim and real unchanged.

| Node | Keys | Metadata |
| --- | --- | --- |
| `JointState` (generic) | `joint_position`, `joint_velocity`, optional `actuator_effort` | `proprio`, per-joint names and units from the IR (rad or m) |
| `LinkPose` / `EEFPose` (generic) | `position`, `orientation` | `frame` (world / base), `rotation="quat_wxyz"` |
| `Camera` (generic, through the render pipeline) | `rgb`, `depth`, `segmentation`, `intrinsics`, `extrinsics` | `image_metadata` / `depth_metadata`, `source`, `fps`; segmentation labels map to scene entity names, not backend IDs |
| `Contact` (component) | `net_force` per body; optional `points` | frame per body; "unknown" (NaN) until the first physics step, normalizing Genesis 1.5's `None` |
| `Tactile`, `IMU`, ... (components) | per sensor | declared capability; native implementations allowed |

> **Rendering differs by backend, and that's acceptable.** RGB images can't be identical across renderers. The contract fixes geometry (intrinsics, extrinsics, depth semantics, segmentation labels) and lets appearance vary. Each camera's metadata records the renderer and quality tier (e.g. `renderer="mjwarp_raytrace"`, `"nyx"`, `"isaac_rtx"`, `"cycles"`), so datasets know what produced each image.

<a id="act"></a>

## 8. Actions and the control stack

Every physics backend implements **joint targets** (position, velocity, effort) through actuators with the IR's physical gains. Above that, a **controller node** turns a higher-level action (end-effector pose, delta, twist) into joint targets. The bundled backends default to the **portable bounded IK solver** for EEF pose control.

![Control stack](img/control-stack.svg)

### Portable by default, one definition

Built-in controllers are usually the fastest and best integrated (they run inside the backend's step, on its device). Each is registered as an **override** of the standard controller node, so it must meet that node's definition: the target frame, what "delta" is relative to, clamping, rate. The conformance kit checks it by tracking reference trajectories within tolerance.

Use `solver="portable"` to request the same solver explicitly for a drift check or cross-simulator benchmark. Its kinematic model comes from the asset IR. Genesis and the Isaac family retain their built-in IK as `solver="native"`; unconstrained local updates can stall near joint limits, which is why these adapters default to bounded portable IK. The action metadata identifies the actual solver.

### PyRoki vs cuRobo

|  | PyRoki | cuRobo |
| --- | --- | --- |
| Runtime | JAX: CPU, GPU, TPU, AMD | CUDA only (NVIDIA) |
| Batched | vmap over envs | yes, very fast |
| Collision-aware planning | basic (spheres, costs) | full motion generation, MPC |
| Role | default / parity IK | planner, demo generation |

**Action spaces** carry UniEnv's `action_metadata(control=..., mode=..., frame=..., rotation=...)`, so a policy, dataset or wrapper can tell an absolute end-effector pose in the base frame from a joint-position delta without guessing.

See the [end-effector control guide](../guides/eef-control.md) and
[Phase 2 control validation](control-validation.md) for the implementation contract and measurements.

### Asset actuators and compiled action spaces

**Inspect the asset to design the controller; inspect the compiled controller to build the policy.** `Asset.actuators(asset_ref)` returns named authored drives from the canonical asset IR. Accept an already loaded `Asset` without reloading it. Each drive describes what the caller commands: target kind, transmission, units, signed gear, and physical command bounds. Report known omissions rather than presenting a partial import as complete. Discovery does not promise backend support.

A controller selects an ordered list of drives with `actuators=`. Each selected scalar drive contributes **one action column**, even when it moves several joints. Retain `joints=` as shorthand for existing one-to-one joint drives; reject ambiguous use of both selectors. Selecting two independent finger drives gives two commands; mapping a single “grasp” action to both is a separate controller choice. Do not wrap an existing position servo in a second position loop. Keep mixed position and effort commands in explicitly named groups.

After scene compilation and binding, the controller exposes:

- `action_space`: the shape and bounds the policy actually sends, in selection order;
- `action_fields`: each column’s drive name, target meaning, units and physical range. If normalized, distinguish the policy range from physical bounds. Never invent finite bounds for an unbounded drive;
- `binding_report`: how this world implements each drive and relevant feature. Use native support first. Allow a named, validated approximation only under the configured policy, and report its limits. Otherwise refuse the requested binding. Never silently drop a column, change its units, or reinterpret a tendon command as an individual joint target.

**Examples.** On Shadow, MuJoCo can bind `rh_A_FFJ0` to a sum of two joint angles. A target of 1 radian requests a *total* of 1, not 0.5 at each joint; its range is 0–3.1415 rad. On an Isaac route lacking this drive, strict binding refuses. A future tested torque-based approximation could expose the same action contract with explicit opt-in; it is not an existing capability. Tetheria’s `right_index_A_tendon` instead targets a routed cable: 0.08 means 8 cm (range 0.058520–0.110387 m). These examples both have unit gear; in general actuator coordinates need not equal the bare transmission coordinates. Do not use a fixed joint-angle split as a substitute for cable wrapping.

**Current slice.** See [named actuator commands](../guides/eef-control.md#command-authored-actuators-by-name) for CPU MuJoCo direct, fixed-sum, and spatial tendon drive support. Spatial discovery describes ordered routing and actuator-space position, and binding requires the unscaled canonical native asset. Portable export and approximation on another backend need separate implementations and behavioral validation.

<a id="native"></a>

## 9. Native code and universal visualization

### Native nodes

A node can be written for one or more specific backends and declares e.g. `backends = {"blender"}`. In-process code can access the backend’s native handle (the `bpy` scene, Genesis `Scene`, Isaac stage, `mjModel` / `mjData`). Hosted native handles stay on the host: task-side nodes can contribute supported JSON native elements without receiving those handles. The composer:

- Accepts it only on matching backends. Elsewhere, either an error (`required=True`) or skipped with a note (`required=False`, for looks-only nodes).
- Supports **variants**: `NodeVariants(blender=StudioLook, isaacsim=RtxLook, default=BasicLook)` picks per backend, for example rich lighting in Blender and a plain default elsewhere.
- Marks a task that needs a native node as non-portable in the support matrix, automatically.

### Native elements: what nodes put into the simulator before the build

Some things must exist in the simulator before it is built: MuJoCo sensors are compiled into the model (and into MJWarp's CUDA graph), Genesis sensors are added before `scene.build()`, Isaac sensors are part of its scene config. Rather than a portable spec type for each of them in `SceneSpec`, a node contributes **native elements** to the scene while it is constructed (Section 3, "Nodes contribute to the scene"):

```python
NativeElement(
    name="wrist_ft",
    backend="mujoco",          # override-key grammar: backend, backend.variant, backend:role, family, "*"
    kind="sensor",             # resolved by that backend's handler for this kind
    data={"type": "force", "site": ("arm", "link7_ft")},   # plain JSON data
)
```

| Rule | Behavior |
| --- | --- |
| Applied at build | Each backend registers a handler per `kind` (entry-point group `unienv_sim.native_elements`): MuJoCo adds the sensor to the `MjSpec` before compiling, Genesis before `scene.build()`, Isaac to its scene config. The handler validates `data` and fails with a clear error naming the element and its owner. Elements for other backends are ignored, and recorded as such. |
| Data, not code | Elements are plain JSON data, so they reach a physics process elsewhere (remote execution) and go into recordings. An in-process escape hatch taking a Python callable exists for prototyping, and is marked non-recordable. |
| After the build | `world.native_element(name)` returns what was built (a MuJoCo sensor address, a Genesis sensor object, an Isaac sensor), for the node that added it. |
| Not only sensors | Anything a backend-specific node needs before the build: MuJoCo tendons or equalities added on the fly, Isaac physics materials, Genesis MPM emitters, a Blender compositor node. |

**Sensors are node contracts with implementations per backend**, not scene specs. The user only writes the node:

```python
ForceTorqueNode(world, "wrist_ft", mount=("arm", "link7"))   # contract: (N, 6) wrench, N and N·m, in the sensor frame
IMUNode(world, "base_imu", mount=("go2", "base"))           # specific force m/s², angular velocity rad/s, orientation wxyz
```

- **The contract** (units, frame, sign conventions, what is measured) is the node's, and the conformance kit tests it against analytic cases: an IMU at rest reads +g up and a known spin rate on the gyro; a force/torque sensor under a hanging known mass reads m·g; a tactile pad under a known box reads its weight on the right taxels; a range sensor facing a wall at 2 m reads 2 m.
- **Implementations**: a native one per backend where registered (it contributes native elements in its constructor and reads them after the build, e.g. MuJoCo `force` + `torque` site sensors from `sensordata`), otherwise the generic one, derived from state and components (wrench from `Contact` and constraint forces). The node picks at construction, through the native-override mechanism; `impl=` forces one. The choice is in the build report and in the output metadata (`computed="native"` or `"derived"`); a derived reading is never presented as equivalent.
- **Noise, latency and dropout** are not part of a sensor's contract; they are the sensor-realism wrapper nodes (Section 17), so real and simulated sensors share a schema.
- **Portability across backends** comes from the node configuration, which the environment records: replaying on another backend recreates the sensors through that backend's implementations. A recorded scene holds the native elements of the backend it ran on.
- **What stays a portable scene element**: cameras, lights and splats. They are render-side, and the render pipeline itself needs them portably (one camera drawn by several renderers, split and remote renderers, the overlay and the viewer).

Planned sensor nodes, in order: IMU, force/torque, joint torque, tactile (per-taxel pressure on a link's surface region), range / lidar rays against collision geometry.

### Universal viewer (viser)

One browser viewer for every backend, built on [viser](https://viser.studio) the way [mjlab's viser viewer](https://mujocolab.github.io/mjlab/main/source/viewers.html) is for MuJoCo Warp, but fed only by what every backend produces: the SceneSpec, the **visual assets** (exported once as GLB per link) and the **L0 state** each frame.

- **Build**: one viser mesh handle per link and env from the visual assets; deformable surfaces and particle surfaces as dynamic meshes; splats through viser's Gaussian splat support.
- **Update**: link poses from `state[entity]["body_pose"]` (or forward kinematics from the joint state when a backend doesn't fill it), vertex positions for deformables. That is all, so it works the same for MuJoCo, MJX, MJWarp, Genesis, Isaac, a remote host or a recorded episode.
- **Envs**: a chosen subset (a `mask`), laid out in a grid or one at a time, since streaming thousands of envs to a browser isn't useful; mjlab caps at 32.
- **Panels**: camera images, plots of observations and rewards, an episode scrubber for recordings, and buttons wired to node actions (reset, pause, step).
- **Remote**: the viewer subscribes through UniEnv's remote execution, so it runs on a laptop while training runs headless on a server.
- **Known limit** (shared with mjlab): visual randomization (colors, textures, sizes) isn't reflected unless the `VisualMaterials` component publishes its changes to the viewer.

### Debug drawing: native first, then a depth-aware overlay

One API, `viz.arrow()`, `viz.frame()`, `viz.points()`, `viz.lines()`, `viz.sphere()`, `viz.mesh()`, `viz.text()`, in world coordinates, per env, with a lifetime (one frame, or until cleared).

**Debug drawing is opt-in.** The `viz.*` calls do nothing, and cost nothing, unless something that consumes them is enabled: the viewer, a camera's `rgb_debug` output, or a backend's own window. When enabled, each primitive goes to up to three places:

| Destination | How it's drawn |
| --- | --- |
| **Viewer** | Always, as viser primitives. |
| **Camera images, natively** | Only when the renderer can draw into its own scene **and keep the drawing out of the clean `rgb`**, e.g. MuJoCo rendering once without and once with user geoms in `mjvScene`. A renderer declares this as a capability (`debug_draw_separate_pass`); occlusion and lighting are then correct for free. Native drawing that would also show up in `rgb` (debug objects added to the shared scene) is used only for the backend's own window. |
| **Camera images, as an overlay** | Otherwise (e.g. MJWarp's ray tracer): the pipeline rasterizes the primitives with the camera's intrinsics and extrinsics into color and depth, and composites them where they are **nearer than the scene depth**, so an arrow behind the robot is hidden behind it. Only the scene's depth is needed, from this renderer or another one (below). |

The overlay is **not backend-specific**: it is part of the core render pipeline and needs only the camera's intrinsics and extrinsics (from the `CameraSpec`), the primitives (world coordinates) and a depth image from whichever renderer supplies depth for that camera. One implementation serves every backend; only the native path is per backend. Drawn primitives appear only in `rgb_debug`, never in `rgb`, so training and datasets stay clean.

### The render pipeline: outputs from different renderers

Each camera output can come from a different renderer. The pipeline renders each renderer once per camera tick for all the cameras and outputs that need it, then composes:

```python
CameraSpec("front", intrinsics=..., pose=...,
           outputs={"rgb": "genesis.nyx",          # path-traced colour
                    "depth": "genesis.raster",     # cheap, exact depth
                    "seg_link": "genesis.raster",
                    "rgb_debug": "overlay"})       # rgb + depth-aware debug drawing
```

![Render pipeline](img/render-pipeline.svg)

- **Why mix**: a path tracer gives the best colour but is slow and noisy for depth and segmentation; a rasterizer or MJWarp's ray tracer gives exact depth and labels cheaply. The tianji scene already does this by hand (Nyx RGB, depth and segmentation from a second Genesis camera).
- **What has to hold**: every renderer contributing to one camera uses the same camera model (intrinsics, extrinsics, resolution) and the same geometry. The render conformance check's projection test is what guarantees the outputs line up pixel for pixel; a mixed pairing is listed only after it passes.
- **Geometry that only one renderer has**: A camera can explicitly pair splat RGB with a rigid-only depth, segmentation or normals route. Per-output `includes_splats` metadata makes the mismatch visible. A depth-tested overlay still requires depth that sees the splats. For liquids, routes must declare deformable-surface support.
- **Metadata**: each output records the producing renderer (`renderer="genesis.nyx"`, `"genesis.raster"`, `"overlay"`) and its eligible global rows (`render_env_ids`). Query a segmentation output's label table with `world.render_pipeline.segmentation_labels(camera_name, level)` after build; each `seg_*` output's metadata also carries it (see Segmentation below).
- **Render masks**: `render_mask` restricts split renderers, not fused renderers. The overlay uses the intersection of the rows available from its RGB and depth routes. Dense camera observations fill rows outside the output's render mask with zero (`rgb`/`rgb_debug`), NaN (`depth`/`normals`), or −1 (`seg_*`). In particular, unrendered depth is distinct from a rendered background pixel (+∞). Direct pipeline render calls return compact arrays; a call-time mask further intersects the eligible rows.
- **Intrinsics presets**: the core accepts an application-registered name in `CameraSpec.intrinsics` and resolves it to `Intrinsics` before routing. Presets specify an exact resolution; the core does not infer rescaling and ships no calibrations.

### Runtime camera and light control

Entities move through `write_state` and actuator targets; cameras and lights move through the render pipeline, so every renderer drawing them (fused, split or remote) applies the change at its next render:

```python
pipe = world.render_pipeline
pipe.set_camera_pose("front", pose)                         # (7,): the same pose in every env
pipe.set_camera_pose("front", poses, mask=env_mask)         # (n, 7): one pose per selected env
pipe.camera_pose("front")                                   # (N, 7): current poses

pipe.set_light("sun", pose=pose, illuminance=6e4)           # fields of the light's own type and units
pipe.set_light("lamp", power=Uniform(400, 900), mask=env_mask)
pipe.set_dome(intensity=1.5, rotation=0.3)                  # dome values (not its texture)
pipe.light("sun")                                           # current values

snapshot = pipe.render_state()                              # camera poses and light / dome values, (N, ...)
pipe.write_render_state(snapshot, mask=None)                # restore, e.g. for replay
```

| Rule | Behavior |
| --- | --- |
| Frames and units | Poses are position + wxyz, in the world frame, or relative to the mount for a camera with `mount=(entity, link)` (it keeps following the link). Light fields keep the units of their type: `illuminance` in lux for `DistantLight`, `power` in lumens for the others, dome `intensity` in nits per texel. Values may be fixed or distributions; distributions are drawn from the core's seeded streams. |
| Only values, never structure | Pose, color, temperature, intensity / power, cone angle and softness, radius / size, and dome intensity, rotation and tint. Changing a light's type, adding or removing lights, or swapping a dome or background texture is structural (Section 3). |
| Which renderers | A light is addressed by name. It applies to every renderer whose selected `Lighting` option contains that light, including a light the renderer approximates (a `RectLight` drawn as a spot keeps its name and source). Lights extracted by the core (the dome's key light) follow `set_dome`. A name that no renderer draws is an error. |
| Per environment | A camera pose may always differ per environment. A light or dome value may differ per environment only on renderers declaring it (`LightingCapabilities.per_env`); otherwise a call with per-environment values or a partial mask is an error naming the renderer, never one value silently used for all. |
| Until when | A set value holds until the field's next resample point: camera poses at reset, lighting at reload. `runtime_control=True` on a `CameraSpec` or a light hands the value to the program for good: the spec's value is the initial one, and resets and reloads no longer overwrite it. |
| Recording | `render_state()` is recorded with the physics state when cameras or lights are runtime-controlled (camera outputs already carry `extrinsics` per frame), so replay renders what was seen. |

### Segmentation

Segmentation has four levels, each its own camera output, so one camera can produce several at once:

| Output | One ID per | Label |
| --- | --- | --- |
| `seg_entity` | robot, object, slot, deformable (actor / instance level) | `"mug"`, `"arm"`, `"target"` |
| `seg_link` | link of an entity | `"arm/link4"`, `"target.mug/body"` |
| `seg_visual` | visual geometry element of a link (a mesh or primitive of the asset IR) | `"arm/link4/visual_1"` |
| `seg_class` | user-assigned semantic class | `"cup"`, `"robot"` |

- **Keys never contain a nesting separator.** Output names use `_` (as `rgb_debug` does), because observations are flattened with `/` or `.` when recorded. The old single `seg` output is renamed `seg_link`; there is no alias. Labels are values, not keys, so they use `/` to read naturally.
- **The user picks the levels; nothing finer is rendered.** A renderer renders at the finest level among those requested for that camera, never finer, and derives the coarser requested levels from the same ID image with one lookup (a gather on the GPU, NumPy on CPU renderers). Asking only for `seg_entity` uses a renderer's native entity IDs where it has them (Genesis `segmentation_level="entity"`, Isaac instance segmentation); requesting a level finer than a renderer's `RenderCapabilities.seg_levels` is an error at build. `seg_class` is derived from link-level IDs (per-link classes), so it needs `link` or finer.
- **IDs are assigned by the core, not by backends.** The core numbers everything deterministically from the scene: entities in scene order, links in each asset's canonical order, visuals in IR order, classes alphabetically; `0` is background, `-1` an unrendered row. Every renderer maps its native IDs onto these, so the same pixel gets the same ID on every renderer, in every environment and across rebuilds, and masks compare directly across simulators. Slot choices share the slot's entity ID; at finer levels each choice's links and visuals have their own IDs (`"target.mug/body"`).
- **Classes**: `RobotSpec.semantic` / `ObjectSpec.semantic` (optional string), overridable per link through `LinkOverride.semantic` (e.g. `"gripper"` on finger links); pixels without a class get `0`.
- **Labels**: `segmentation_labels(camera, level)` returns `{id: label}`; the output metadata carries the same table.
- **Conformance**: per declared level, IDs and labels match the core's table, pixels agree with the projected known geometry, and derived levels agree with native ones; the lookup cost is measured per renderer.

### Any physics with any renderer

Because rendering is a separate role (Section 2), MuJoCo Warp physics can get Cycles, RTX or Nyx images, and Genesis physics can get MJWarp's cheap batched cameras when VRAM is tight. Re-rendering a recorded episode is the same mechanism with no physics at all: recorded state goes straight into a renderer's `sync()`.

<a id="backends"></a>

## 10. Backends, capabilities and components

Every physics backend implements the World interface, so every physics backend gets the generic nodes; every render backend implements the renderer interface. What differs is which **components** each role can offer, and that follows from its capabilities. Each backend package declares one capability table per role, read by the composer and the generated support matrix. Values below are from this session's research (2026-12-06): local source reads for Genesis 1.5 / MuJoCo 4.0, docs for the rest.

| Capability | MuJoCo | MJX | MJWarp | Genesis | Isaac Sim / Lab | Blender |
| --- | --- | --- | --- | --- | --- | --- |
| **Roles** | physics + render | physics | physics + render | physics + render | physics + render | render |
| **Physics role** |  |  |  |  |  |  |
| World type | World | FuncWorld (+ stateful adapter) | World | World | World | ❌ n/a |
| Parallel envs | 🟡 processes | ✅ vmap | ✅ GPU | ✅ GPU | ✅ GPU | ❌ n/a |
| Compile / startup | ✅ none | 🟡 XLA JIT | 🟡 Warp, cached | 🟡 Quadrants, cached | 🟡 Kit start / Warp | ❌ n/a |
| Object slot modes (`slot_modes`) | `park`, `reload` | `reload` | `park`, `reload` | `park`, `reload` | `park`, `reload` | n/a |
| Per-env asset overrides (`per_env_overrides`) | [Declared paths](../guides/asset-overrides.md#distributions-in-overrides) | [Declared paths](../guides/asset-overrides.md#distributions-in-overrides) | [Declared paths](../guides/asset-overrides.md#distributions-in-overrides) | [Declared paths](../guides/asset-overrides.md#distributions-in-overrides) | Mass, COM, inertia; joint default position, armature, friction, damping; actuator kp/kd, effort and control range | n/a |
| Cloth / soft | ✅ flex | ❌ not provided | 🟡 flex, experimental | ✅ PBD cloth and tetrahedral FEM; 🟡 rod via FEM beam | Not exposed (PhysX and Newton have upstream solvers) | ❌ n/a |
| Liquids / granular | ❌ no | ❌ no | ❌ no | ✅ SPH / PBD / MPM liquids; MPM granular, snow, elastoplastic | Not exposed (upstream Newton MPM) | ❌ n/a |
| Devices | ✅ CPU | ✅ JAX CPU / CUDA (ROCm unverified) | 🟡 CUDA; ROCm Warp (Instinct) | CPU and NVIDIA CUDA; experimental AMD ROCm rigid physics only (upstream, not verified here) | NVIDIA CUDA only | ❌ n/a |
| **Render role** |  |  |  |  |  |  |
| Renderers | classic GL, Filament | ❌ none: pair with one | Warp ray tracer | Rasterizer, batch (Madrona), Nyx | RTX tiled, Newton Warp | Cycles, EEVEE |
| Batched cameras | 🟡 per camera | ❌ n/a | ✅ yes, cheap | ✅ batch / Nyx | ✅ tiled | 🟡 serial by selected row and camera |
| PBR materials | ✅ Filament | ❌ n/a | ❌ base color only | 🟡 full raster; Nyx scalar r/m | RTX: base color, scalar metallic/roughness, emissive (and native MDL); Warp: base color | 🟡 full metallic/roughness model except imported AO |
| Image-based lighting | ✅ Filament; classic: skybox | ❌ n/a | ❌ background only | ✅ Nyx | RTX: native dome; Warp: uniform ambient, no texture lighting | ✅ world HDRI |
| Gaussian splats | ❌ no | ❌ n/a | ✅ RGB/depth | ✅ Nyx RGB only (build-time pose shared by all envs) | Newton Warp: RGB, degree-zero SH; RTX/NuRec not exposed | ✅ native Blender 5.3 RGB (.ply; .spz import available); geometry passes separate |
| Outputs on (`output_devices`) | host arrays | n/a | CUDA arrays | host or Torch `cuda` (raster); Torch `cuda` (batch, Nyx) | CUDA arrays | host arrays |
| Draws with (`graphics`) | OpenGL via EGL or OSMesa; Filament via Vulkan (GPU or lavapipe) | n/a | Warp on NVIDIA CUDA | OpenGL via EGL or OSMesa; Madrona on NVIDIA CUDA; Nyx on Vulkan with NVIDIA CUDA or upstream-documented AMD ROCm/HIP | Kit RTX (NVIDIA); Newton Warp on NVIDIA CUDA | Cycles CPU/vendor compute; EEVEE Vulkan/OpenGL |
| **Typical use** | reference physics, parity anchor | JAX pipelines, gradients | fast RL, cheap cameras | multi-physics, rich materials | photoreal batched cameras | offline renders, figures |

**MJX is a FuncWorld**, the one functional backend: its state is an immutable JAX pytree passed through pure, jittable functions, so a **pure-JAX path** (MJX's FuncWorld with functional nodes) keeps `jit`, `lax.scan` over whole rollouts and autodiff where supported by the upstream solver. For everything else it is wrapped by UniEnv's **stateful adapter** (`FuncWorldBasedWorld`, below), after which it behaves like every other backend and the stateful generic nodes, controllers and tasks work unchanged; each functional call is still jitted, only the loop between calls is Python. The generic nodes need functional versions only for use on the pure-JAX path; MJX's own functional nodes cover that first.

### Array placement and graphics paths

`RenderCapabilities.output_devices` describes where native image arrays are returned (`cpu` is host memory,
`cuda` is device memory, also the PyTorch device name on ROCm). The composer checks it against the device of a **fused** world. Physics keeps its own
`devices` field. Split renderers choose their own output device if the world's is unsupported; camera observations
are converted by the pipeline. A renderer returning a NumPy array can still draw on a GPU.

Each renderer variant declares ordered `Graphics(api, devices, verified)` entries. A device family is `cpu`,
`<vendor>:<compute-api>` (e.g. `nvidia:cuda`, `nvidia:rtx`, `amd:hip`, `intel:oneapi`, `apple:metal`), or
`gpu:<api>` for vendor-neutral graphics (e.g. `gpu:opengl`, `gpu:vulkan`). `devices` documents supported upstream
paths; `verified` is the subset exercised here. For example, `Graphics("vulkan", ("gpu:vulkan", "cpu"),
("gpu:vulkan", "cpu"))` says the same API can draw using a hardware ICD or software Mesa. The [support matrix](../backends/support-matrix.md)
marks verified paths separately.

`make_world(..., render_options={"mujoco": {"device": {"filament": "cpu"}}})` chooses software Vulkan for Filament.
The `graphics` and `device` keys optionally pin an API or drawing device family and may be variant-keyed mappings.
Default selection is the first available verified path, unless a backend selects a documented path for its
already chosen runtime (Genesis Nyx detects a ROCm PyTorch build). A pinned path is never silently replaced,
even when it is unverified. Loaders with process-wide state (notably EGL vs. OSMesa) may require a fresh process. An optional lazy
`RenderRole.graphics_setup` checks and prepares local loaders before simulator imports; the composer exposes the
selected `(api, device)` pairs as `Renderer.graphics_paths` and passes options separately from physics options.
Each renderer instance holds paths only for its routed variants, including when ranked asset sources require several
instances of the same backend. Remote roles resolve availability inside each host, not in the client interpreter.

Output metadata carries `render_api`, `render_device` (device family), `render_gpu` (local renderer index when known,
otherwise `None`), and optionally `render_hardware` (driver-reported name) and `render_vendor`. Overlay metadata
inherits its base RGB renderer's drawing provenance. The conformance projection probe runs both fused and split
pairings for every verified local path, reporting each separately; `--graphics-path BACKEND.VARIANT/API/DEVICE`
can force a documented path for verification.

### Adapters from functional to stateful

UniEnvPy provides adapters for whole environments (`FuncEnvBasedEnv`), policies (`FuncPolicyBasedPolicy`), worlds and nodes:

| Adapter | Behavior |
| --- | --- |
| `FuncWorldBasedWorld(func_world)` | A `World` holding `world_state`; each lifecycle call (`step`, `reset(mask)`, `reload`, `reload_stage2`, `after_*`) calls the functional method and stores the returned state. For `unienv-sim` it also maps the World interface (`state()`, `write_state(fields, mask)`, `set_actuator_targets`) onto the functional versions the plugin provides. |
| `FuncWorldNodeBasedNode(func_node, world)` | A `WorldNode` holding its `node_state`; each lifecycle method reads the current world state from the adapted world, calls the functional method, and writes back both. Priorities and spaces are copied. The world state is threaded through nodes in priority order, the same order `FuncWorldEnv` uses, so behavior matches. |

### Components planned per backend (first versions)

`Contact` and `BodyProperties` are built on MuJoCo, MJWarp and Genesis; the rest are planned. Every row also gets all generic nodes through its World. Sensors (IMU, force/torque, tactile, ...) are not components: they are sensor nodes with native implementations per backend (Section 9, native elements).

| Backend | Components | Likely overrides of generic nodes |
| --- | --- | --- |
| MuJoCo (CPU) | renderers classic / Filament; `Contact`, `BodyProperties`, `Deformables` (flex) | none needed (CPU, cheap calls) |
| MJX | `Contact`, `BodyProperties`; no render role (pair with MJWarp's or any renderer) | functional nodes for the pure-JAX path; the stateful path uses the generic nodes through the adapter |
| MuJoCo Warp | renderer ray tracer (splats); `Contact`, `BodyProperties` | `LinkPose`, `JointState` from GPU arrays inside the CUDA graph |
| Genesis | renderers Nyx, batch, rasterizer; `Contact`, `BodyProperties`, `Particles` (MPM / SPH / PBD), `Deformables` | `LinkPose` |
| Isaac Lab PhysX / Newton | `Contact`, `BodyProperties` (Newton approximates restitution via `solref`); renderers Kit RTX / OVRTX (default) or Warp | IMU, joint-cut ForceTorque and differential-IK EEF; Newton also has native Range and solver JointTorque for implicit servos |
| Blender | renderers Cycles / EEVEE; render role only; `VisualMaterials` not yet shipped | n/a (no physics World) |

<a id="process"></a>

## 11. Processes and environments

Some simulator combinations need different environments: Isaac Sim pins its own Python, and GPU packages can pin different CUDA and NumPy stacks. Others can run together: MuJoCo, MJWarp and MJX all support the Python 3.13 version required by the `bpy` 5.3 pip wheel. UniEnv can mix environments through **remote execution** when necessary:

- Each backend package runs in its own env, or Docker image, and can be hosted by a `RemoteServer`.
- The task process composes local and remote worlds, renderers and nodes: e.g. MJWarp physics locally and a remote Blender renderer.
- The asset converter runs where its tools are (USD → MDL baking needs Kit), writes to the shared cache, and everyone else reads from it.
- The universal viewer is just another remote subscriber.

<a id="verify"></a>

## 12. Verification

| Check | What it does | Runs |
| --- | --- | --- |
| Asset parity | Kinematics, inertia, limits, actuator step response and collision, per asset × backend (Section 4). | on asset change; nightly |
| Drift between backends | Same SceneSpec, same initial L1 state, same joint-target sequence (from the portable solver) on two backends; per-step drift of L0. Not required to be zero (physics differs), but it must not get worse: CI fails when a metric is at least 10% higher than in the last release, ignoring values below a numerical floor. | per backend pair, nightly |
| Deformable calibration | The calibration suite (Section 6) per material × backend; fitted overrides and remaining error stored with the material. | on material or backend change |
| Replay gate | A task's demos replay to success on their own backend (≥ 0.8), the do-nothing policy fails, and two replays agree. | per task × backend, before calling it supported |
| Contract tests | The World interface on every backend (state round trips, the compatibility rule, masks, ordering, both reload stages), the generic nodes on top of it, and each component against its contract: spaces, metadata, shapes, the NaN-before-first-step rule. | CI per backend package |
| Controller conformance | Each built-in controller tracks reference end-effector trajectories within tolerance of the standard controller definition (frame, delta semantics, clamping). | CI per backend package |
| Render conformance | Each renderer draws reference scenes with known geometry: projected positions of known points match the intrinsics and extrinsics, depth is metric and matches the geometry, segmentation labels are entity names, declared PBR / env-map / splat support shows in probe images. | CI per backend package |
| Physics × render pairing | For each supported pairing, a scene stepped on one backend and rendered on the other: rendered link positions match the physics poses, deformable vertices line up. | nightly, per pairing in use |
| Generated support matrix | Built from capability declarations plus the latest check results, published with each release, with tiers (verified / best effort / experimental). | release |

<a id="example"></a>

## 13. What using it looks like

```python
from unienv_sim import SceneSpec, RobotSpec, ObjectSpec, CameraSpec, Pose, Uniform
from unienv_sim import Alternatives, Alternative, Lighting, DomeLight, Background, DistantLight
from unienv_sim import Asset, make_world, make_env
from unienv_sim.nodes import JointStateNode, CameraNode, TaskNode, TaskSignals
from unienv_sim.controllers import EEFPoseController

scene = SceneSpec(
    control_dt=1 / 15,
    robots=[RobotSpec("arm", asset=Asset.load("robots/tianji_marvin_wuji.usd"))],
    objects=[ObjectSpec("mug", asset=Asset.load("objects/mug.glb"),             # glTF keeps PBR
                        pose=Uniform(...), mass=Uniform(0.2, 0.4), resample_on="reset")],
    cameras=[CameraSpec("front", resolution=(1280, 720), intrinsics=my_calibrated_intrinsics, pose=...,
                        outputs={"rgb": None, "depth": None})],
    lighting=Alternatives(                                           # chosen per renderer, see "Ranked alternatives"
        Alternative(100, Lighting(dome=DomeLight(texture="hdri/studio.exr"), lights=())),
        Alternative(0, Lighting(background=Background(texture="hdri/studio.exr"), dome=None,
                                lights=[DistantLight("sun", illuminance=5e4, angle=0.)])),
    ),
)

world = make_world(scene, physics="mjwarp", num_envs=64, seed=0)   # render defaults to the same backend (fused)


class PickPlace(TaskNode):                                          # reward / termination / success as one node
    def evaluate(self, state):
        lifted = state["mug"]["root_pose"][:, 2] > 0.9
        return TaskSignals(reward=lifted * 1.0, terminated=lifted & False, success=lifted)


env = make_env(world, [
    JointStateNode(world, "arm_state", entity="arm"),
    CameraNode(world, "front_cam", camera="front"),
    EEFPoseController(world, "eef", entity="arm", links="right_tcp", mode="delta", frame="base"),
                                                   # bounded portable IK; solver="native" opts in where provided
    PickPlace(world, max_episode_steps=300),
])                                                 # info["success"] is promoted to the top level
context, obs, info = env.reset(seed=0)

# Same task, photoreal frames: physics stays in MJWarp, cameras rendered by a remote Blender
world = make_world(scene, physics="mjwarp", render="blender",
                   render_host="tcp://localhost:7701", render_mask=first_two_envs)
```

<a id="roboverse"></a>

## 14. Lessons from RoboVerse

| Take | Avoid |
| --- | --- |
| Fail fast: a missing feature raises or warns, naming the backend. | Breadth before verification: 12 backends, but only MuJoCo and Isaac Sim verified per release. |
| A replay gate and task health check before calling a task supported. | Migrating thousands of tasks without one (3,083 → 62 after the gate). |
| Honest support tiers. | A support matrix written by hand that drifts from the code. |
| One success signal, separate from termination; a fixed evaluation protocol. | Twelve evaluation loops with four different success rules. |
| Hybrid rendering (MuJoCo physics, another renderer). | Control reduced to joint targets, with end-effector control rewritten inside each task. |
| Gaussian splats as a first-class camera input. | Putting every optional feature on the handler: N methods per feature, `NotImplementedError` where missing. |
| Version-pinned simulator ranges. | Alphabetical joint order; body counts that differ by backend. |

<a id="roadmap"></a>

## 15. Roadmap

**Feature parity**, the point at which code from `unienv-genesis`, `unienv-mjwarp` and `unienv-isaacsim` may move in, means the physics and rendering adaptors for those backends are done in `unienv-sim`.

### Phase 0

**Asset IR and converters** for the robots we use (Franka FR3 + hands, Tianji Marvin + Wuji) and a YCB subset: importers (URDF, MJCF via `mjSpec`, USD), exporters (MJCF, URDF + GLB, USD), loss reports, parity checks on MuJoCo and Genesis. Smallest step that pays off on its own: it fixes the PBR-through-MJCF problem in Genesis today.

### Phase 1

**SceneSpec, the World and renderer interfaces and the generic nodes** on MuJoCo CPU, MJWarp and Genesis (both roles, fused), built from the existing `unienv-mjwarp` and `unienv-genesis`; `CameraNode` over each backend's renderer, and `Contact` as the first component. L0 / L1 state, the drift check between MuJoCo and MJWarp as the first backend pair. **All three are registered as plugins** (Section 16) from the start, so the plugin API is exercised by first-party code.

### Phase 2

**Controller nodes**: the standard controller definition, built-in controllers registered as overrides (Genesis, Isaac), portable mink/PyRoki IK (MuJoCo, MJX, MJWarp), cuRobo planning service second. Re-express the tianji teleop control path on it.

### Phase 3

**Visualization**: the viser viewer for every backend (from visual assets and L0 state), the debug drawing API (native first, depth-aware overlay otherwise), the render pipeline with outputs from different renderers; L0 recording and **Blender as the first render-only backend** (remote `bpy`, using the `cip-render` experience); split physics / render pairings and per-role asset export.

### Phase 4

**Isaac Lab 3** as a normal (stateful) World, building on the collaborator's `reload_stage2` restructure. **MJX** afterwards (MuJoCo Warp comes first, in Phase 1), as its own package: a FuncWorld on the JAX implementation, used statefully through UniEnvPy's `FuncWorldBasedWorld`. The generated support matrix and nightly parity runs; publish tiers.

### Phase 5

**Deformables and particles**: `DeformableSpec`, the cached rest meshes and particle samplings, the `Deformables` / `Particles` contracts, native MuJoCo/MJWarp flex simulation and the calibration suite, and Genesis PBD cloth, FEM volumes, and SPH/PBD/MPM particles.

<a id="plugins"></a>

## 16. Backend plugins

A new simulator (Drake, SAPIEN, MuJoCo Playground variants, a lab-internal engine) should be addable from an **external package**, with no change to the core and no fork. A plugin provides a **physics role** (a World, the handler of Section 2), a **render role** (a renderer), or both, plus whatever **components** each role supports; a physics role gets every generic node for free. The rule that keeps this honest: **first-party backends are plugins too**. They live in the same repository as the core, but each as its own package with its own heavy dependencies, registered through the same entry points as an outside plugin, so the plugin API can't fall behind what the built-in backends need:

```
unienv-sim/                      # one repository
  packages/
    unienv-sim/                  # core: SceneSpec, asset IR, generic nodes, registry, conformance kit
    unienv-sim-mujoco/           # first-party plugins: each its own pip package and entry point
    unienv-sim-mjx/
    unienv-sim-mjwarp/
    unienv-sim-genesis/
    unienv-sim-isaaclab/
    unienv-sim-blender/          # render-only
```

Keeping them in one repository means a change to a contract and every first-party plugin's adaptation land in one commit, and CI runs each plugin's conformance kit against the core it was changed with. Keeping them as separate packages means a user installs only the simulators they use, and a remote host installs only its own.

![Plugin discovery and resolution](img/plugin-discovery.svg)

### Extension points

Each is a Python entry-point group. A package can provide any subset; a backend package usually provides only the first.

| Entry-point group | Key → value | Example |
| --- | --- | --- |
| `unienv_sim.backends` | backend name → a `BackendSpec` with a physics role, a render role, or both, each with its components (and overrides) | `drake = "unienv_sim_drake.spec:BACKEND"`; a render-only package such as a Blender, Unreal or splat renderer registers here too |
| `unienv_sim.components` | `"<backend>:<Kind>"` → a component (or an override of a generic node) for a backend the package *doesn't* own | `"genesis:Tactile" = "tacto_gs:Tactile"`, `"genesis:VisualMaterials" = "my_pkg:Materials"` |
| `unienv_sim.asset_importers` | format → importer into the asset IR | SDF, Gazebo worlds, OnShape exports |
| `unienv_sim.asset_exporters` | target → exporter from the IR, returning files plus a loss report | Drake's SDFormat dialect |

Native nodes (Section 9) need no registry: they are ordinary classes that declare `backends = {...}`, imported by whoever uses them.

### The backend spec

The spec module must import nothing heavy, so `python -m unienv_sim backends` can list every installed backend, its version, its capabilities, components and contract support without importing Isaac Sim or Genesis. The simulator is imported only when `make_world` asks for it.

```python
# unienv_sim_drake/spec.py: imports only unienv_sim, never pydrake
from unienv_sim.plugins import BackendSpec, PhysicsRole, RenderRole, PhysicsCapabilities, RenderCapabilities, Hosting

BACKEND = BackendSpec(
    name="drake",
    physics=PhysicsRole(
        world="unienv_sim_drake.world:DrakeWorld",        # the handler; "module:attr", resolved lazily
        world_type="world",                                 # or "funcworld"
        components={"Contact": "unienv_sim_drake.components:Contact"},
        overrides={},                                         # e.g. {"LinkPose": "...:FastLinkPose"}
        asset_targets=("drake_sdf", "urdf"),                  # physics export: no visuals
        capabilities=PhysicsCapabilities(parallel_envs="processes", devices=("cpu",),
                                         deterministic="per_process"),
    ),
    render=RenderRole(                                        # omit for a physics-only backend
        renderer="unienv_sim_drake.render:DrakeRenderer",
        asset_targets=("gltf",),                              # visual export: no collision
        capabilities=RenderCapabilities(outputs=frozenset({"rgb", "depth", "seg_link"}), batched=False,
                                        material_channels=frozenset({"base_color"})),
    ),
    contracts={"World": ">=1.0,<2", "Renderer": ">=1.0,<2", "Contact": ">=1.0,<2"},
    hosting=Hosting(python=">=3.10", extras="sim", docker="ghcr.io/me/drake-sim:1.2"),
)
```

```toml
# pyproject.toml of the plugin
[project.entry-points."unienv_sim.backends"]
drake = "unienv_sim_drake.spec:BACKEND"

[project.optional-dependencies]
sim = ["drake>=1.40"]          # heavy part: only in the env that actually hosts the simulator
```

### Resolution rules

| Situation | Behavior |
| --- | --- |
| Two packages register the same backend name | Error at discovery, naming both distributions. Backend names are global; the convention is `unienv-sim-<backend>` on PyPI. |
| Two providers for `"genesis:Tactile"` | Error unless the user chooses: `impl="my_pkg"` when creating it, or `[components] "genesis:Tactile" = "my_pkg"` in `unienv_sim.toml`. No hidden priority. |
| A generic node with an override available | The override is used; `impl="generic"` forces the generic version (useful when debugging a mismatch). |
| Plugin's World contract doesn't match the core | The backend is listed but disabled, with the reason. A mismatch on one *component* contract disables only that component. |
| A scene needs a capability the backend doesn't declare | `make_world` fails before importing the simulator, naming the backend and the missing capability (e.g. "liquids: needed by ObjectSpec 'water'"). |
| A task uses a component the backend doesn't have | Error at composition naming the kind and listing which installed backends provide it. |
| Physics and render roles from different packages | Paired through `sync()`: zero-copy in the same process when devices match, otherwise through remote execution. The pairing is listed in the support matrix only after the pairing check passes. |
| One package, both roles | Fused by default; `render="other"` splits them on request. |
| Quick experiments, no packaging | `unienv_sim.plugins.register(spec)` at runtime, same checks; marked "unregistered" in listings. |
| Disabling a plugin | `UNIENV_SIM_DISABLE=drake,my_pkg`; nothing from it is imported. |

### Versioned contracts

There are three kinds of contract. The **World interface** (Section 2) is the one every physics backend must meet and the only thing generic nodes depend on. The **renderer interface** is the one every render backend must meet. Each **component kind** (`Contact`, `BodyProperties`, `VisualMaterials`, ...) has its own. A contract is a `Protocol` class plus a written spec of spaces, metadata keys, lifecycle phases and edge cases (mask handling, both reload stages, NaN before the first step), versioned with semantic versioning: a minor version adds optional fields or keys, a major version changes meaning. The core supports the current and previous major version of each contract for one release cycle.

### Conformance kit

`pip install unienv-sim[conformance]` provides a pytest plugin that turns the core's own verification into something any backend author runs:

```
pytest --pyargs unienv_sim.conformance --backend drake --report conformance-drake.json
```

- **World interface** (physics role): state round trips (write then read), masks, canonical ordering against the asset IR, both reload stages, then the generic nodes' own tests on top of it.
- **Renderer interface** (render role): the render conformance scenes of Section 12: projection, metric depth, segmentation labels.
- **Components**: contract tests for each component the spec claims, at the claimed versions.
- **Overrides**: each override must match the generic node it replaces within tolerance on the reference scenes.
- **Asset parity** on bundled reference assets: a two-link arm, a Franka FR3, a box with known inertia, a mug with full PBR maps, a tendon-coupled finger.
- **Capability probes**: each declared capability is exercised (declared liquid `particles` must pour; declared full `material_channels` must render the reference mug's metallic map).
- **Drift** against MuJoCo CPU as the reference, on the reference scenes; reported, not gated.

The JSON report (plugin version, core version, environment, results) ships with each plugin release. The support matrix reads it: a backend is **conformant** when its latest report passes on the current contracts, **declared** when it only has a spec, and **experimental** when it says so. The website lists every backend that registers.

### Backends that run in another environment

The spec's `hosting` field says what the simulator needs. The user's environment installs the plugin *without* its heavy extra (spec only); the hosting environment, Docker image or machine installs it *with* it and runs `python -m unienv_sim host drake`, a UniEnv `RemoteServer` for that backend. `make_world(scene, "drake", host="tcp://...")` then returns a remote World. Generic nodes run in the task process by default. A [configured `HostNode`](../guides/remote-hosting.md#run-configured-nodes-on-the-host) places an installed generic or native action/observation provider in the physics host, with actions and observations piggybacked on physics ticks. On split render hosts such as Blender, installed native render nodes can access the native scene during host-local hooks. This is how Isaac Sim (pinned Python) and Blender (`bpy` on Python 3.13) fit next to a Genesis or MJWarp process.

> **What a plugin author does.** (1) For a physics role, write the World: build from SceneSpec, the lifecycle, `state()`, `write_state()`, joint targets and index maps. That alone gives joint state, end-effector control, tasks, recording and the viewer, and it can be paired with any existing renderer. For a render role, write the renderer: build visuals, `sync()`, `render()`; it can then render any existing physics backend. (2) Add components for what each role offers (contacts, extra camera outputs, ...). (3) Write a spec module and one entry point. (4) Pick an asset target the core already exports, or register an exporter. (5) Run the conformance kit and ship its report. Nothing in the core changes.

<a id="tasks"></a>

## 17. Tasks, success and recording

### Success

Every environment reports `info["success"]`: a boolean of shape (N,), **separate from termination** (an episode can end without success, and a task may keep running after success). Exactly one task node owns it. UniEnv's `WorldEnv` nests each node's info under the node's name, so the `unienv-sim` composer lifts the task node's `success` to the top level; this needs no change to UniEnvPy. Whether success also terminates the episode is the task's choice (`success_terminates`).

### Recording: state is the source of truth

| Recorded | Contents |
| --- | --- |
| Per step | The action, the observations chosen for recording, the L0 / L1 state dictionary, and `info` (including `success`). |
| Per episode | The SceneSpec, the build report (including asset identity and licences), the per-env seeds, the physics and render backends with their versions, and the outcome. |
| Images | Only when asked for (stored as video), since state plus scene can regenerate them. |

Recordings use UniEnvPy's existing replay buffers and storage, which already carry spaces and metadata, and export to LeRobot through the existing `unienv_data` writer. Two kinds of replay:

- **State replay**: write each recorded state back and render; exact on any backend, so the same episode can be re-rendered with any renderer (e.g. Blender) at any time.
- **Action replay**: start from the first recorded state and re-simulate the recorded actions; diverges across backends, and is what the replay gate uses.

### Sensor realism

Noise models, observation and action latency, and camera image processing come later, as **wrapper nodes** around the components and the action path, so the components themselves stay ideal and every backend shares one implementation.

### Determinism

Best effort, and never at a performance cost:

- **The core's scene sampling is reproducible per environment.** Draws are counter-based: every value is a function of (seed, env index, that env's episode count, field), computed for all selected environments in one vectorized operation. A given seed gives the same sampled scene per environment on every backend, whichever other environments reset at the same time, with no per-environment loop.
- **Simulator-internal randomness is seeded at the granularity the simulator supports** (`PhysicsCapabilities.seeding`: `none`, `global` (one seed for the batch, derived from the world seed) or `per_env`). Finer seeding is never emulated (no splitting batches, no one-by-one resets).
- **No bitwise guarantee**: GPU backends with atomic reductions (MuJoCo Warp among them) can vary between runs. The `deterministic` capability says what a backend offers, and tests never depend on more than it declares.

<a id="repo"></a>

## 18. Repository and engineering

```
unienv-sim/
  packages/
    unienv-sim/src/unienv_sim/
      scene/          SceneSpec, specs, distributions, slots
      assets/         asset IR, composition, importers, exporters, cache, parity checks
      state/          state spaces, the compatibility rule, forward kinematics
      world/          World and Renderer interfaces, make_world, pairing and sync, render pipeline
      nodes/          generic nodes, task base, recording
      controllers/    standard controller definition, PyRoki / cuRobo solvers
      components/     component contracts (Contact, IMU, BodyProperties, Deformables, Particles, VisualMaterials)
      viz/            viz API, overlay rasterizer, viser viewer
      plugins/        BackendSpec, registry, entry points
      conformance/    pytest plugin, reference scenes and assets
    unienv-sim-mujoco/    unienv-sim-mjwarp/    unienv-sim-genesis/
    unienv-sim-isaaclab/  unienv-sim-blender/   unienv-sim-mjx/
    unienv-sim-assets/       versioned asset library and resolvers
    unienv-sim-collection/   object catalogue and affordances
  docs/
```

| Topic | Decision |
| --- | --- |
| Python | Core: `>=3.10`. A backend package may narrow its range to what its simulator supports (Isaac Sim and Blender's `bpy` pin specific Python versions); remote hosting covers the mismatch. |
| CUDA | `>=12.8` for GPU backends (needed for Blackwell GPUs). |
| Releases | All packages in the repository are released together, with one version and one tag. |
| CI | On every pull request, on GitHub-hosted runners: the core without simulators, and the MuJoCo CPU backend with its conformance kit. Nightly and on demand, on the verification host (scheduled outside GitHub): `scripts/nightly.py` runs each backend serially, with hosted assets, physics drift, render pairing checks and generated evidence. GPU jobs require per-job memory and utilization headroom; reaching the wait limit defers the job and leaves the previous support snapshot in place. |
| Performance | Best effort for now; dedicated tuning rounds later. |
| Tests | Three levels. Core unit tests (`packages/unienv-sim/tests`) for backend-independent logic, importers included on small fixture files. The conformance kit runs one small shared set of reference assets and scenes against every backend (contracts, asset parity, capability probes, drift), so a new backend is covered by registering. Backend packages test only what is specific to them. |

<a id="decisions"></a>

## 19. Decisions

| Decision | Options | Leaning |
| --- | --- | --- |
| Canonical interchange file format | (a) USD + glTF + sidecar, (b) MJCF via mjSpec, (c) URDF + GLB + sidecar, (d) IR JSON + mesh files | Decided: (d). The IR round-trips through JSON, so IR JSON plus its mesh / texture files is a lossless store with no sidecar. USD is the main export format (Isaac, Newton, exchange); MuJoCo gets MJCF generated through `mjSpec`; Genesis, PyRoki and cuRobo get URDF + GLB. Any format works as input. |
| Where SceneSpec lives | New package, or inside UniEnvPy | Decided: the new `unienv-sim` repository; UniEnvPy stays simulator-free. |
| Repository layout | One repository per backend, or one repository with a package per backend | Decided: one `unienv-sim` monorepo, with core and a plugin package per backend. `unienv-sim-assets` owns the asset library, licence policy and resolver plugins; `unienv-sim-collection` owns the object catalogue. The portable asset IR and composition live in core. |
| Default IK | Backend built-in, PyRoki (JAX), cuRobo (CUDA) | Bounded portable IK (mink for one environment, PyRoki for batches); built-in IK is an opt-in on Genesis and Isaac; cuRobo for planning. |
| Drift tolerance | Report only, absolute thresholds, or regression thresholds | Decided: report per backend pair and reference scene; CI fails when a drift metric is at least **10% higher than in the last release**, ignoring values below a small numerical floor so float noise can't trigger it. Contact-rich scenes compared by outcome distributions over many seeds. |
| MJX path | A normal World, a FuncWorld, or both; JAX or Warp implementation underneath | Decided: MuJoCo Warp and MJX are separate packages with their own implementations; **MuJoCo Warp first**. MJX later, as a FuncWorld on the JAX implementation, used statefully through `FuncWorldBasedWorld`. |
| Name | `unienv-sim`, `unienv-scene`, ... | Decided: `unienv-sim`. |
| Reference backend for deformable calibration | Genesis, MuJoCo flex, or per representation | Decided: per representation: MuJoCo for rods and cloth, Genesis for volumes and particles. |
| What a backend loads for a role it isn't playing | Nothing (enforced), or its own choice through the lazy handles | Decided: its own choice; the handles make unused assets free, and the conformance kit reports which exports each role triggered. |
| Syncing a separate renderer | Every physics step, or only when a camera is due; all envs, or a chosen subset | Decided: only when a camera is due, and only the envs in its `render_mask`. |
| Supplied per-backend file disagrees with the canonical source | Error, warning, or silently trust the supplied file | Decided: error by default; `strict=False` warns and marks the asset in the support matrix. Never silent. |
| Rasterizer for the debug overlay (core, one for all backends) | nvdiffrast, a small Warp rasterizer, or offscreen OpenGL / EGL | Decided: a small Warp rasterizer on the device where the depth image already is; offscreen GL as the fallback. |
| Debug drawing | Always on, or opt-in | Decided: opt-in. `viz.*` calls are no-ops unless the viewer, an `rgb_debug` output or a backend window consumes them; drawings never appear in `rgb`. |
| Contract versioning | One version for everything, or one for the World interface plus one per component kind | Decided: one version for the World interface plus one per component kind (`World 1.x`, `Contact 1.x`). |
| Different objects in different envs | Native per-env assets, emulation, or user's choice | Decided: slots with a user-chosen mode, `ObjectSlot("target", choices=[mug, bowl, can], mode=...)`, the choice drawn per env from the core's seeded streams. `"native"`: the backend's own support (for example Isaac multi-asset spawning, if masked choice changes are supported; Genesis heterogeneous entities fix that assignment at build). `"park"`: every choice is built in every env and the active one is placed; the inactive ones are frozen and parked apart, out of reach, hidden from cameras (spread apart even when a backend can filter their contacts per environment, for example via MJWarp’s batched geom margins). `"reload"`: one choice for all envs per reload; no variety within a batch, and every change costs a rebuild. Default: first declared mode in native → park → reload. Reject unsupported modes or empty capability sets at composition. The state has one entry per slot (the active object) plus its choice index. |
| Collision filtering | Per-backend bitmasks, or explicit pairs and groups in the IR | Decided: explicit exclude pairs and named collision groups in the asset IR, translated by each exporter and checked by the asset parity tests. Importers turn the bitmasks and exclude pairs already in an asset (MJCF `contype` / `conaffinity` / `<exclude>`, URDF / USD filters) into pairs and groups first. |
| Asset override distributions | Build-only knobs or masked runtime edits | Decided: `per_env_overrides` names paths generated from the override dataclasses, such as `link.mass` and `actuator.kp`. Each declared field can differ per environment and be rewritten for selected rows at the owner’s `resample_on`, without a rebuild. Masked reload events still require `masked_reload`. Build-only parameters are not declared. |
| Default Newton renderer | Isaac Lab OVRTX or Warp ray tracer | Decided: OVRTX on `isaaclab-newton`; `renderer="warp"` remains explicit. Do not silently fall back or load Kit into the OVRTX process. Keep captures synchronous unless the caller opts into one capture of latency. The `newton` extra uses NVIDIA's package index (`https://pypi.nvidia.com`) for the OVRTX distribution; OVRTX and OVStage are governed by the NVIDIA Software License Agreement and Product Specific Terms for Omniverse. The `newton-warp` extra needs neither wheel. |
| Kit-less PhysX route | Keep Kit PhysX, or add OvPhysX without removing Newton | Decided: opt into `physics="ovphysx"` using Isaac Lab's `OvPhysxCfg` with OVRTX. It does not import Kit or change the `isaaclab` route. NVIDIA's package index (`https://pypi.nvidia.com`) supplies the pinned wheels subject to the NVIDIA Software License Agreement and Product Specific Terms for Omniverse. |
| Renderer hardware | One ambiguous `devices` field or separate graphics and array placement | Decided: `output_devices` is native array placement; ordered `Graphics` paths declare drawing API, upstream devices and the verified subset. Explicit unavailable selections error. |
| Seeding | Each backend's own randomness, or the core's | Decided: the core draws all scene randomization (poses, masses, materials, slot choices) from per-env seeded streams, so one seed gives the same sampled scene on every backend. |
| Timesteps | Identical physics `dt`, or a shared control rate | Decided: the control rate is shared; each backend chooses its physics `dt` and substeps, recorded in metadata. |
| Real robots as a backend | A plugin with a "real" physics role, or separate | Deferred: how far `unienv-sim`'s components generalize to UniEnv as a whole (and to `RealWorld`) is decided later. |
| Reference assets for the conformance kit | Which assets can ship in an Apache-2.0 package | Checked 2026-12-06: Menagerie `franka_fr3` is Apache-2.0 (its LICENSE must ship with it; the copy in `unienv-genesis` lacks it); YCB scans are CC BY 4.0 and Google Scanned Objects CC BY 4.0 (attribution in NOTICE; the MJCF/URDF wrappers are MIT); `wuji2_hand` is MIT; the Tianji Marvin and first Wuji hand models carry no license, so they stay out. The PBR mug comes from Poly Haven (CC0); the two-link arm, box and tendon finger are written for the kit. |
| Success signal | A new node signal, or an info key | Decided: `info["success"]`, (N,) boolean, separate from termination, owned by one task node and lifted to the top level by the `unienv-sim` composer. |
| Recording format | Images, state, or both | Decided: state is the source of truth (L0 / L1 per step, scene and seeds per episode) in UniEnvPy's replay buffers; images only on request; LeRobot export through `unienv_data`. |
| First-class L2 native state | Always extract L1, or expose a native-only snapshot and restore path | Decided: `native_state_space`, `native_state(mask)` and `write_native_state(packet, mask)` carry fixed device-resident arrays including controller state. Load arrays as-is; validate only schema and indices used to address storage. No model identity or recorded-version gate. Callers must rebuild the same scene and backend; a compatible shape does not make physics defined in a different scene. `state()` derives portable L0/L1 and the compatibility flag returns both. `NativeReplay` uses native-only recordings without stepping; backend and version provenance are informational. Save integration memory, mutable parameters and the last-solve inputs needed by sensors; recompute other derived values where possible. |
| Sensor realism | In the components, or as wrappers | Decided: later, as wrapper nodes. |
| Determinism | Bitwise guarantees, or best effort | Decided: best effort at no performance cost. Core scene sampling is per-environment reproducible through vectorized counter-based draws; simulator randomness is seeded at the granularity the simulator supports (`seeding`: none / global / per_env), never emulated more finely. |
| Python, CUDA, releases |  | Decided: Python `>=3.10` (backend packages may narrow it), CUDA `>=12.8`, all packages released together. |
| Performance targets |  | Deferred: best effort now, tuning rounds later. |
| Batch size | Optional batching (`None` for one env), or always batched | Decided: always batched in unienv-sim (`num_envs >= 1`, shapes `(N, ...)`); UniEnv core and real-robot adaptors keep `batch_size=None`; the per-environment schemas match, and `BatchifyWrapper` / `UnBatchifyWrapper` bridge sim and real. |
| Conflicting providers | Error, priority numbers, or explicit user choice | Decided: error unless the user picks one explicitly (`impl=` or `unienv_sim.toml`). No hidden priority. |
| Listing third-party backends | Any package, or only ones with a published conformance report | Decided: list any that register. |
| Backends that support different things (lighting, materials, asset formats) | Per-feature fallback rules, or ranked complete options | Decided: ranked `Alternatives`, chosen per consumer: an explicit per-backend override, else the highest priority needing no fallback, else the fewest fallbacks (or highest priority with `select="priority"`), approximated through a fixed, reported table. Meaning-changing fallbacks (lost per-env variation) are never applied. Lighting first, then asset sources and materials. |
| Lighting model | One env-map field, or typed lights plus separate background and dome | Decided: UsdLux-style typed classes (`DistantLight`, `PointLight`, `SpotLight`, `RectLight`, `DiskLight`, `Background`, `DomeLight`); lumens for local lights, lux for distant lights, nits for backgrounds and domes, one scene exposure. |
| Segmentation levels | One `seg` output, or one output per level | Decided: `seg_entity`, `seg_link`, `seg_visual`, `seg_class` (no `/` or `.` in keys); the renderer renders only the finest requested level and derives coarser ones with one lookup; IDs are assigned by the core, identical across renderers; labels like `"arm/link4"`. Slot choice entities stay `"<slot>.<choice>"`, so entity and choice names may not contain `.`. |
| Scene editing by nodes | Frozen at `make_world`; editable at any time; contributions at construction only | Decided: nodes add, remove or replace scene elements while they are constructed; the scene freezes at `make_env` / first build / `freeze_scene()`, then validation and spaces run on it; reading spaces before the freeze is an error; elements record their owner. Runtime value edits deferred. |
| Blender recording export | Add a shot IR; bake renderer placement; export only pixels | Decided: consume canonical L0 packets through `EpisodeRenderer` and bake the Blender renderer's placement into editable transforms and native Geometry Nodes animation bakes. An explicit shared layout offsets each env; direct lights are linked per row, and `sim/` is verifiable while users edit surrounding Blender data directly. Pack bakes by default; very large bakes can use a native relative bundle. A local Blender interpreter can reopen disk-backed episodes from a different Python environment. |
| Sensors | Portable sensor specs in `SceneSpec`, or nodes with per-backend implementations | Decided: sensor nodes own the contract; native implementations inject `NativeElement`s (plain data, applied by per-backend handlers at build) through scene contributions, with a generic derived implementation as fallback marked `computed="derived"`. Cameras, lights and splats stay portable scene elements. |
| Storing hosted assets | Ship IR and per-simulator exports, or only sources | Decided: `unienv-sim-assets` resolves sources-only packages with manifests and digest pins. The verified local source store supports offline builds; derived IR and exports use separate, content-addressed entries under the same cache root. |
| Feature parity | Per-feature ad hoc fallbacks, or one policy | Decided: one ladder (native → exact → mapped → baked → approximated → dropped → refused) with a rule table per domain; every rung below native is a reported `FallbackItem` with its category; meaning-changing rules are opt-in; derived artifacts are cached; conformance checks exact and mapped claims and measures approximations. |
| Asset versions (our library) | Unversioned, or semantic versions with checked rules | Decided: `unienv-sim-assets` uses `major.minor.revision`, independent of the core manifest schema. A revision preserves kinematics, element structure and shape within tolerance; a minor preserves kinematics and each link's collision union within tolerance; a major has no compatibility guarantee. |

---

Draft for discussion. Backend capability values come from this session's investigation (2026-12-06): local source reads of Genesis 1.5 / gs-nyx 0.1.12 and MuJoCo 4.0.1, and docs for MJWarp, Isaac Lab 3.0, Newton and RoboVerse 1.0. Cells marked "unverified" have not been tested.
