# MuJoCo

For native settings, see the generated [MuJoCo](native-options/mujoco.md) option reference.

`unienv-sim-mujoco` runs [MuJoCo](https://mujoco.org) 4 on the CPU, with classic OpenGL and Filament renderers. It is the parity anchor for drift comparisons.

```bash
pip install -e "packages/unienv-sim-mujoco[sim]"     # MuJoCo >=4.1.0,<4.3
```

The entry point is light: discovery does not import MuJoCo or create a graphics context.

<!-- generated sharp bits -->

## Physics

- Multi-env stepping uses MuJoCo's persistent native batch (`mujoco.batch.Batch`) with its C++ worker pool. `threads` overrides the automatic worker count.
- Physics options (in `make_world(..., options={"adapter": {...}})` or `scene.physics.backends["mujoco"]["adapter"]`): `timestep` (default: a divisor of `control_dt` near 2 ms), `substeps`, `iterations`, `integrator` (default `implicitfast` on rigid scenes, `discrete` with flex), `cone`, `impratio`, `threads`, and `render_gpu` (below). The timestep times substeps must divide `control_dt`. Unknown options raise.
- **Per-env body properties.** Persistent native Batch shares one `MjModel` and expands only fields that need per-row values. Mass edits scale inertia and recompute constants on the selected rows. Portable restitution maps to a direct `solref` at the actual physics substep. The component refuses restitution ≥ 1 and does not overwrite an authored native direct-format `solref`. Friction or restitution on explicit contact pairs is not overridden by the component.
- **Slots.** Park slots switch collisions off per environment: parked geoms get zero `contype` and `conaffinity`, and are frozen, spaced apart and hidden. Activating a variant also refreshes MuJoCo’s derived body collision masks. Explicit MJCF `<pair>` elements bypass those masks; their row-local `pair_margin` suppresses solver constraints if either endpoint is parked. Reload slots compile only the selected variant. Masked reloads redraw selected rows within the same model topology; native slots are not supported.
- **Native handles.** `world.native_batch` is the live Batch handle. `world.native_snapshot(row)` returns a detached effective `(MjModel, MjData)` with current poses and leaves Batch active. `world.native_model(row)` returns a detached model in Batch mode and a live model with one environment or in legacy mode. The legacy mutable `world.native` pair `(base_model, tuple[MjData, ...])` warns before switching to per-row stepping until full reload; use `native_model(row)` with the corresponding `MjData` in that mode. Rows with identical model settings may share a live model. If you install caller-owned models with `native_batch.set_models(...)`, Batch mode rejects framework row edits that require model expansion. Legacy mode keeps those models: framework edits mutate a model in place when only one row uses it, or copy it before editing when several rows share it. No native handle is safe to mutate while the world steps or renders.
- **Determinism.** Replay from a clean reset is bitwise on the same binary, CPU and settings; there is no native RNG to seed. Portable L0/L1 state does not promise a bitwise solver restart. `native_state(mask=...)` captures a packed native packet, including activations, integration memory and row-local runtime model parameters. Restore with `write_native_state(packet, mask=...)`. See the [state guide](../concepts/state.md) for the caller’s scene and backend responsibilities.
- **Object scale.** A positive scalar or isotropic `Vec3` resizes the local collision and visual model at full build. Density is preserved unless `ObjectSpec.mass` sets the final mass. Per-env scale distributions and non-unit scale for native height fields or SDF geoms are unsupported.
- Not part of the portable contract: particles, native-only actuator transmissions, solver and keyframe state. Fixed roots cannot take nonzero twist. On supplied MJCF with several joints on one body, virtual intermediate links have FK poses but no native body id (`-1`).

Components: `Contact` (per-body net contact force, NaN until the first step), `BodyProperties`, and `Deformables`.

**Deformables.** Native point-DOF flexes use the canonical rod edges, cloth triangles or volume tetrahedra unchanged. They support two-way rigid contact, cloth self-collision, link attachments and masked state writes/resets. Rods use native bending and a separate axial edge equality. By default it keeps segments near their rest lengths. Explicit `stretch_stiffness` sets axial rigidity `EA` in newtons (edge spring stiffness is `EA / rest_length`). One equality applies to the whole rod, so the fit is approximate for nonuniform edges. The pinned-rod test measures the extension under distributed gravity at two mesh resolutions and two stiffnesses. Cloth is an isotropic membrane and shell, not a material with three independently tunable moduli. Volumes use the discrete Neo-Hookean model. Use the discrete integrator and a suitably small timestep; no particle families or one-way coupling are declared. See [deformable parity and calibration](../design/index.md#deform).

### Pair-specific friction

The recordable [`contact_pair` native element](../concepts/native-elements.md#pair-specific-friction) works on MuJoCo CPU, MJWarp and MJX; other physics backends ignore it and report `ignored` under `build_report()["native_elements"]`. It adds explicit pairs for **all** mask-compatible geom combinations between the selected bodies, respecting existing exclusions and MuJoCo’s static, welded and parent–child body filters. A body exclusion suppresses duplicate dynamic contacts. The pairs inherit the compiled contact mix (including priority, compliance, dimension, margin and gap) except for the supplied friction coefficients. A scene-wide MuJoCo contact override still takes precedence.

Multiple elements can share a sponge or a hand link, but cannot cover the same geom pair, even in reverse order or if the pair was authored in MJCF. `BodyProperties` friction and restitution writes and sampled geom overrides of these fields refuse explicitly paired geoms. Set the coefficients at build time. Park slots on CPU and MJWarp suppress and restore these pairs just like native MJCF pairs; reload slots rebuild them for the selected choice.

### Physical joint speed limits

MuJoCo has no native passive speed constraint. The CPU adapter's default
`device_substep_clamp` instead clips actual CPU-resident scalar hinge/slide
`qvel` just before each solver substep and on the final state returned by
`step()`. The build reports an **approximation**. Loads and contacts can exceed
the cap inside integration and affect displacement and last-solve forces.
Velocity/kinematic observations describe the clipped state; force/contact
observations keep the last solver sample. Direct state writes and direct
native stepping are not covered until the next adapter `step()`.

On capped worlds, `native_snapshot()` retains the last solved contact
manifold even without a registered Contact reader. Current poses and body
twists are refreshed separately using kinematics only. Native position and
velocity sensors may require forward stages on a detached scratch state;
their refresh does not overwrite the last solved acceleration/force channels.
Capped world build/step or sensor refresh refuses Python-binding registrations
of `mjcb_passive`, `mjcb_contactfilter`, `mjcb_sensor`, or `mjcb_time`, including
late registration before the affected call. It never clears a callback.
Process-global callback reconfiguration concurrent with a world operation
and callbacks installed outside the Python API are outside this supported
path. A capped model with native plugins is refused after native compilation
(which may initialize plugins internally), before allocating or forwarding
runtime simulation rows. Uncapped behavior is unchanged.

This path does not move GPU state to the host or change actuator command limits
or `planning_velocity`. Unsupported or ambiguous coordinates (including
coupled joints, participating tendons, loop constraints, and deformable
scenes) are refused. Rank/transport can carry the authored value in IR; an
exported MJCF alone still cannot enforce the cap. Use `['reject']` to require
native support. See [fallback policy](../guides/native-options.md#joint-velocity-limit-fallbacks).

The pre-clamp impact inventory checked exact package versions at public index
`7fae6dd9457d5a806db7941f825d4c579ba13ab1` and gated NC index
`8e7ee3aaae486dd8130a853c55e9535372a7109a`. None of the 149 public or 7 NC
physics versions (58 articulated) authored a finite physical cap in canonical
IR. The 47 packaged USD files at those pins also had no active authored PhysX
or Newton max-joint-velocity opinion. Nine then-unpublished ReplicaCAD
fixtures did author caps. These are historical scope observations; the new
CPU path does not change any earlier release verdicts.

## Rendering

| Variant | API | Outputs | Notes |
| --- | --- | --- | --- |
| `mujoco.gl` (default) | Classic OpenGL via EGL (GPU, verified) or OSMesa (CPU; verified with Mesa 25.1.7, requires libOSMesa) | RGB, depth, segmentation, normals, `rgb_debug` | Fastest; debug text labels need it |
| `mujoco.filament` | Headless Vulkan via GPU or Mesa lavapipe (both verified) | RGB, depth, segmentation, normals, `rgb_debug` | Image-based lighting from a textured `DomeLight` |

- Both renderers return NumPy arrays on the host. To draw the selected renderer on CPU, specify `render_options={"mujoco": {"device": "cpu"}}`. In a scene that routes both variants, use `render_options={"mujoco": {"device": {"filament": "cpu"}}}` to keep classic GL on EGL. Classic GL needs `libOSMesa` and a fresh process if EGL was already loaded; Filament needs the installed Mesa lavapipe ICD. OSMesa projection and viewport rebuilds passed with Mesa 25.1.7 in a fresh process; Filament lavapipe passed separately. The default is the first available verified path.
- `render_options={"mujoco": {"render_gpu": 0}}` pins a Linux NVIDIA index. `"auto"` prefers NVIDIA GPU 0 when available (EGL honors numeric `CUDA_VISIBLE_DEVICES` ordering); `"system"` respects the loader configuration. The legacy physics `render_gpu` option is still accepted. EGL selection is process-wide. Output metadata distinguishes the API, drawing device family, index (when known), and driver-reported hardware.
- Both variants produce RGB, metric optical-axis depth and `seg_entity`, `seg_link`, `seg_visual`, and `seg_class`. Both map native geom IDs to canonical IDs. `normals` are **geometric** normals reconstructed from depth, in OpenCV camera axes, facing the camera, NaN for background; they are not shading or normal-map normals.
  Native visual geometry in supplied render assets must have a canonical match for `seg_visual`; an unmappable visible geom fails the build.
- Both variants draw canonical deformable surfaces and assign `entity/surface/surface` visual IDs. `VisualMaterials` supports row-local base RGBA for ordinary meshes on either variant. A separate MuJoCo renderer can draw another backend’s canonical mesh state.
- Debug drawing uses a separate native pass (`debug_draw_separate_pass`): meshes are drawn as wireframes, and text labels need classic GL. Conformance checks that arrows project to their specified length in both this pass and the core overlay.
- **Lighting.** Both variants draw distant, point and spot lights, a uniform dome, and independent color or texture backgrounds. These can vary per environment. Classic GL has seven direct light slots (one more is reserved for ambient); it cannot cast point-light shadows. Filament supports textured domes and approximates dome occlusion with screen-space ambient occlusion. It has a conservative four-light limit. Use [ranked lighting rigs](../concepts/lighting-and-alternatives.md) to select separately for the two variants.
- **Materials.** Classic GL supports base color and legacy shading. Filament also supports scalar metallic and roughness, packed metallic/roughness textures, normal and occlusion textures, and emissive factors and textures. Filament interprets material color factors (including deformable RGBA) as linear, like classic GL; color textures keep their declared color space. Its PBR lighting need not match classic GL's legacy shading. The geometric camera contract is the same on both variants.

### Native 4.1 cameras and tendons

Native free and tracking orthographic views now use `visual/global/fovy` in degrees;
zoom scales the view height. A fixed orthographic camera still uses `camera/fovy`
in length units. Native MJCF can describe fisheye and lens distortion, but 4.1 does not yet guarantee
a rendered projection. For `CameraSpec` with equidistant distortion, UniEnv Sim uses
[guarded pinhole faces and a cubemap remap](../concepts/worlds-and-renderers.md#camera-conventions)
instead of relying on MJCF distortion. Classic GL disables multisampling for both RGB and geometry
on these faces, so depth and labels sample the texel centers used to reconstruct range. This adds
no draws; RGB still uses linear-light bilinear remapping but may show more aliasing at silhouettes.
Ordinary pinhole views retain their configured multisampling. A mixed GL rig caches a separate
MuJoCo rendering context for the single-sample faces when the sample counts differ.

Native MJCF spatial tendons can wrap over consecutive cylindrical idlers or use a
multi-turn spool. A spatial tendon with `springlength="0 L"` and positive `L` now
pulls only; the spring and damper together produce no force while slack. To retain
the old spring/damper behavior above a small positive threshold, follow the upstream
migration and author `springlength="1e-6 L"` explicitly. MuJoCo and both MJX
implementations support the new behavior. Standalone Warp 4.1.0 does not.

## Measurements

From the package README, on MuJoCo 4.0.1, a 72-logical-CPU Xeon Gold 6154 with an RTX PRO 6000, Menagerie FR3 with 2 ms native steps:

| Envs | Workers | `step()` batch/s | `step()` env-steps/s | `step()` + `state()` batch/s |
|---:|---:|---:|---:|---:|
| 1 | 1 | 72,488 | 72,488 | 6,470 |
| 16 | 1 | 5,346 | 85,532 | 3,143 |
| 256 | 16 | 3,759 | 962,294 | 1,064 |
| 1024 | 16 | 823 | 843,164 | 283 |

A warmed 320×240 RGB + depth + segmentation frame on GPU 0 took 1.8 ms on classic GL, 12.9 ms on Filament, and 5.4 ms with Filament RGB and classic-GL geometry. These are measurements, not guarantees. Reproduce them with:

```bash
MUJOCO_GL=egl python packages/unienv-sim-mujoco/benchmarks/batch_and_render.py \
  --asset mujoco_menagerie/franka_fr3/fr3.xml --gpu 0
```

Asset coverage: a corpus smoke built two environments and stepped ten times per asset; 16 of 16 Menagerie models loaded with their supplied MJCF and 15 of 16 with generated MJCF (Stretch's generated export has a too-small mesh volume; load its supplied MJCF with `Asset.load({"*": path})`). A sample of 240 MuJoCo Scanned Objects passed with supplied files. These are load-and-step checks, not exhaustive parity or controller-stability tests.

End-effector tracking on MuJoCo with PD, gravity and contacts is reported in [Control Validation](../design/control-validation.md).

## Conformance

See the [support matrix](support-matrix.md#mujoco) for the latest report.

```bash
MUJOCO_GL=egl python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend mujoco --report mujoco.json
```

### Deformable display normals

Classic GL uses MuJoCo's native smooth flex skin for cloth and volume.
[Textured ClothGrid](../concepts/scene-description.md#deformables) uses a native
flex material with repeating metric UVs. Filament refuses this material.
For cloth with an explicit material `thickness`, GL builds the draw scene
with half that thickness on each side, independently of the flex collision
radius. For example, a 2 mm towel with 8 mm `contact_thickness` is drawn
2 mm thick while its contact radius stays 4 mm. Without `thickness`, GL
retains the native radius. Filament draws both sides of the mid-surface.
Rods rendered as native capsules already have smooth curved normals. Filament
keeps flat shading by default: its custom flex draw consumes normals supplied
by the adapter, so smoothing requires accumulating new normals from the live
vertices at every draw. Set `render_options={"mujoco": {"deformable_shading": "smooth"}}`
to opt in to that work on Filament, or use `"flat"` to show facets on GL.
These modes do not modify physics state. Filament calibrates light and sky intensity before the
linear RGB8 readback and then encodes sRGB once. That avoids amplifying the
readback's quantization into contour bands, with no extra render pass or change
to the normals. It also removes the old readback gain on native emissive contributions;
RGB can differ from older recordings. Depth and label passes are unchanged.

### Restitution across MuJoCo-family solvers

MuJoCo, MJWarp and both MJX implementations map a portable coefficient `e`
to direct `solref = (-K, -B)` with `solimp = (0.995, 0.995, 0.001, 0.5, 2)`.
For physics substep `h` in seconds (not the control period):

```text
K = 3000
g(e) = e - 0.4 max(0, e - 0.9)
B = (1 + g(e) - K h²/2) / h
```

The stiffer spring reduces sinking under sustained loads compared with the
old `K = 100`. Subtracting half a step's spring impulse centres the response
on a contact detected halfway through a step. The top tenth of the range
is compressed to leave a stability margin. Property readback inverts the
map and returns `e`, **not** the observed rebound. First-step overlap is still
`O(v h)` at approach speed `v`: this is not continuous collision detection
(CCD). Use smaller substeps for thin objects. Near-elastic impacts against
legacy positive-format surfaces can gain energy. Requalify pinches: the
old deeper overlap could mask rotation or change the sustained grip force.

World assembly retimes exported contacts from the asset IR, preserving native
`solref` values. When attaching standalone MJCF exports yourself, upgrade
**before** attaching the child or changing its timestep:

```python
from unienv_sim_mujoco.contacts import retime_portable_restitution

changed = retime_portable_restitution(child, 1 / 1020)
```

This updates `solref` in place on an `MjSpec` or `MjModel` and returns the
number of changed geoms. It does not change the simulator timestep or explicit
pairs. If you already changed the option, pass `export_timestep=0.002` (or
the actual source substep). For subsequent retimings supply the previous
step. Only use this on known exports: without the IR a native value identical
to the reserved marker is indistinguishable. The helper recognises the old
`K = 100` and current mapping with the full impedance above and an in-range
coefficient, skipping nonzero priorities and ordinary native contacts.
Priority-2 compliant sponges keep their own direct contact parameters.

The batched impact probe covers `0.1` through `0.99`, sphere and box faces,
rotated contacts, oblique box edges and physics substeps of 1, 2 and 4 ms.
At equal native `priority`, two portable geoms mix as **max(e)** with the default mixing options: the
[MuJoCo contact mix](https://mujoco.readthedocs.io/en/4.1.0/modeling.html#contact-parameters)
takes the componentwise minimum of the negative `solref` values. A zero-e floor
therefore does not absorb a high-e ball. Different priorities select one geom;
authored explicit pairs override geom settings. A portable direct geom supplies
`solref` against an ordinary positive-format geom, but the impedance can still
mix. This is not a cross-backend material-combine policy. Per-geom and per-flex `solmix`
were removed in 4.1. Use the scene-wide `option.solmix` and `option.fricmix` native settings
on MuJoCo and MJX. The standalone MuJoCo Warp 4.1.0 wheel does not consume nondefault
mixing modes.

Rebound still depends on contact geometry, the cone and solve precision. MJWarp
and MJX-Warp map restitution under elliptic and approximate it under pyramidal.
With Warp's float32 **Newton** solver and the **pyramidal** cone,
contact weights grow as `impratio / μ²`. Low sliding friction can make the
Cholesky solve non-finite even without restitution. MJWarp and MJX-Warp warn
at build for potential rigid contacts below the heuristic
`.025 × sqrt(impratio)`, using the explicit pair value, the higher-priority
geom's value, or the native `fricmix` rule at equal priority. Standalone MJWarp
4.1.0 uses the maximum; MJX-Warp also supports minimum and geometric mixing.
This screens the compiled model, not future contacts or per-row property edits. It is not a stability bound:
144 simultaneous contacts produced non-finite state at up to three times
that friction, and some pairs below the threshold never fail. Use the
**elliptic** cone, **CG**, or tune **`impratio`** (lowering it reduces the
pyramidal row weights). Neither cone nor solver defaults change.

By default there are no runtime diagnostics added by the adapters. In MJWarp
and MJX-Warp, `options={"adapter": {"debug_checks": True}}` checks public
`qpos` and `qvel` on canonical `state()` reads and raises `UnienvSimError` on
non-finite state. Debug reads can synchronize the device; `step()` is unchanged.
Contact capacity is the caller's responsibility. Set MJWarp's native
`nconmax`/`njmax` (or MJX-Warp's `naconmax`/`njmax`) as needed. Standalone
MJWarp 4.1 exposes a [per-world overflow bitmask](https://mujoco.readthedocs.io/en/4.1.0/mjwarp/index.html#overflow-detection)
through `model, data = world.native` and `data.overflow`. With `debug_checks`
on, standalone MJWarp also checks this bitmask on `state()` and raises
`UnienvSimError` naming the native flags. MJX-Warp does not check overflow
because its bitmask is not exposed through a public API. Neither adapter
suppresses upstream warnings. See [MJX](mjx.md) for restitution comparisons
and the MJX-Warp sensor limits.

Newton's
[MuJoCo solver docs](https://newton-physics.github.io/newton/1.6.0/solvers/mujoco.html)
distinguish authored raw `solref` from the ordinary `ke`/`kd` mapping. In
[Newton 1.6.1](https://github.com/newton-physics/newton/releases/tag/v1.6.1),
`SolverMuJoCo.register_custom_attributes` registers `mujoco:solref`
(`mjc:solref` in USD) and shape impedance. A CPU import probe retained
`(-100, -950)` and the impedance above in the compiled Newton-MuJoCo model.
The UniEnv Isaac Newton adapter does not currently map portable restitution
through those attributes.
