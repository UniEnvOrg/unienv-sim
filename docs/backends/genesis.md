# Genesis

`unienv-sim-genesis` runs rigid physics and cameras through one batched [Genesis](https://genesis-world.readthedocs.io) scene. It supports `genesis-world>=1.7,<1.8` on Python 3.12 or newer.

For native settings, see the generated [Genesis](native-options/genesis.md) option reference.

```bash
pip install -e "packages/unienv-sim-genesis[sim]"     # genesis-world >=1.7,<1.8
pip install -e "packages/unienv-sim-genesis[batch]"   # optional: the Madrona batch renderer
pip install -e "packages/unienv-sim-genesis[nyx]"     # optional: the Nyx path tracer
```

Use `quadrants>=1.6,<1.7` with Genesis. The adapter checks renderer versions before building a scene. Use the same engine version to record and restore native checkpoints: whole-batch checkpoints include sensor arrays as well as solver state.

| Genesis | `gs-madrona` | `gs-nyx-plugin` | `gs-nyx` SDK |
| --- | --- | --- | --- |
| 1.7.x | 0.0.10 | 0.2.1 | 0.2.1 |

Discovery does not import Genesis. The backend returns **PyTorch tensors on its device**, so write tasks with the world's array backend (`self.backend` in a node) rather than NumPy; Getting Started's task does. On NVIDIA, use `CUDA_VISIBLE_DEVICES` to control which GPUs PyTorch sees before starting the process; on AMD use `ROCR_VISIBLE_DEVICES`. Genesis initialization and its global seed are process-wide.

<!-- generated sharp bits -->

## The Getting Started scene on Genesis

Only the backend name and the device change from the [MuJoCo version](../getting-started.md#the-same-pattern-on-mujoco):

```python
--8<-- "examples/first_scene_genesis.py"
```

Output:

```text
Tensor cuda:0
cube start: [[0.439 0.155 0.3  ]
 [0.538 0.174 0.3  ]]
cube end:   [[0.439 0.155 0.025]
 [0.538 0.174 0.025]]
success:    [ True  True]
torch.Size([2, 240, 320, 3]) genesis.raster
```

The cube starts where it did on MuJoCo: scene draws come from the core's per-environment streams, not the backend, so the same seed gives the same scene on every backend.

## Physics

- Physics runs on CPU or on the Torch `cuda` device family. With NVIDIA PyTorch it uses `gs.cuda`; with ROCm PyTorch it selects `gs.amdgpu`. The [Genesis 1.4.5 initialization guide](https://genesis-world.readthedocs.io/en/v1.4.5/user_guide/configuration/initialization.html) and [1.4.5 release notes](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.4.5) document the AMD path. Genesis 1.7.0 (`genesis/__init__.py`, `utils/misc.py:get_device`) uses Quadrants 1.6.0 and marks AMD experimental. The adapter allows this upstream-experimental path for rigid physics only; deformables and particles require CPU or NVIDIA CUDA. The upstream AMD fixes are for rigid simulation, and we do not have AMD hardware to validate the other solvers. The BuildReport records that status. Genesis replaced its incomplete Vulkan **physics** backend with AMD ROCm in [0.4.0](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v0.4.0); Nyx's Vulkan renderer is independent of that change.
- State is in canonical IR order; root twists and contact forces are in world coordinates. Spherical joints keep their quaternion coordinates; internal floating and planar joints map to grouped native translation and rotation DOFs.
- Drives use native PD where a DOF has one drive; when several actuators share a DOF, their separately clipped forces are summed. Velocity commands are clamped to the intersection of the signed transmission command range and physical velocity limit. Adapter feedback for shared or biased drives is evaluated once per world step; holding that force across multiple native substeps is reported as an approximation.
- Options: `timestep` (default: a divisor of `control_dt` no larger than 2 ms), `substeps`, `rigid` (Genesis rigid-solver options other than the ones the adapter manages: timestep, gravity, batched link information), and `logging_level` (default `warning`). Genesis records go through Python’s `genesis` logger, not its stdout console. Configure Nyx sampling with `render_options={"genesis": {"nyx_spp": 4, "nyx_denoise": True}}` for both fused and split renderers.
- Put scene-level adapter settings such as `timestep`, `substeps` and `logging_level` under `PhysicsSpec(backends={"genesis": {"adapter": {...}}})`. Solver groups such as `rigid` go beside `adapter`.
- In Genesis, `timestep` is the duration of one scene step and `substeps` divides it: `world_subtimestep = timestep / substeps`. MuJoCo, MuJoCo Warp and MJX take `timestep` to mean a single physics substep, so `world_timestep = timestep * substeps`. For example, `timestep=.002, substeps=5` advances 2 ms per Genesis step and 10 ms per MuJoCo-family step. The Genesis default rounds the **number of steps up** to keep each step at or below 2 ms. The MuJoCo family rounds to the nearest count, which can make a step slightly larger than 2 ms (at 60 Hz: 9 × 1.85 ms versus 8 × 2.08 ms).
- Seeding is `global` for the supported rigid backend: one seed per batch, derived from the world seed, used to seed Genesis during native scene construction without changing the caller's Python, NumPy, or Torch RNG streams. CPU worlds neither initialize CUDA nor seed its generators. Rigid dynamics and contact do not call Quadrants' device RNG. Native IK uses one starting point, without randomized restarts. The adapter does not expose native random force fields, noisy probe sensors, or RRT planning, which can call the device RNG; adding these through the native scene handle is outside this seeding contract. Same-process trajectories have been verified for the CUDA rigid-arm probe, not across devices or processes. This does not promise pixel determinism, deterministic soft solvers, or control of Nyx’s path-tracing sampling stream.
- **Slots.** `park` slots keep a native body per choice, held at separated park poses outside the view; switching an occupied shared slot preserves its pose and twist unless overridden. On CUDA, passive single-link free choices with the same layout are read, switched and repinned together through the rigid solver (at least two choices, no hibernation or gradients). `reload` slots load one build-time choice for all rows. Genesis 1.7.0 assigns environments to variants once, at build, and its collider, kinematics and raster visibility tables all depend on that assignment, with no public remap on a masked reset; so `native` slots are not advertised. Masked state writes and resets work; masked structural reload does not. Park is a bounded emulation, not per-row collider disablement: Genesis checks a 10 km region around the active scene and around each separated park pose. Cameras on fused worlds must stay inside that region including their far clip. Park rejects planes on a choice, tilted or downward global planes, and scenes with deformables; use reload instead.
- **Floors.** Standalone fixed floors retain their analytic infinite collider even if their visual uses an independent textured mesh. The canonical link frame and visual extent are retained.
- **Components.** `Contact` reports per-link net force, NaN on selected rows until a physics step. Request `points=N` for up to `N` body-local `[x, y, z, nx, ny, nz]` contact samples per link, NaN padded. `BodyProperties` sets masked, per-environment mass (scaling inertia) and friction. The `ObjectSpec` `mass` and `friction` shorthands can be sampled per environment and are reapplied on reset. Named colliders can have distinct friction, including independent masked `geom.friction` writes. Static restitution in `[0, 1)` (on a collider or via the object shorthand, which replaces the collider value) maps to native contact-solver damping with a time-step-dependent stability floor. It is an approximation: at a 2 ms step a sphere released at 0.40 m over a matched floor rebounded to about 0.05, 0.18 and 0.29 m for coefficients 0, 0.5 and 0.8. Sampled and `BodyProperties` restitution, and unrecognized Genesis-specific contact fields, are refused.
- **Dry friction:** `Joint.friction_hold=True` stiffens positive dry friction without changing the breakaway effort. Genesis shares this setting with joint stops. A moving joint can decelerate and return to the stop faster. The effective `friction_hold` build-report entry lists the affected joints and Genesis `sol_params`.
- **Constraints and tendons.** Point / weld loop closures, scalar joint equalities and simple fixed tendons are restored from the IR (not lost in the URDF export). A force-free unbounded tendon measures length without a constraint; a fixed length on one or two scalar joints becomes a joint equality. For an MJCF position or velocity drive on a one-coordinate tendon, the importer projects the transmission onto that coordinate, preserving work along the equality (not how force is distributed away from it); this supports the Menagerie Panda hand and Robotiq 2F-85 drives. Tendon springs, damping, length intervals and spatial, nonlinear or irreducible transmissions are rejected with a diagnostic. Commands are physical targets: command the Panda fingers in metres, not raw MJCF controls (0–255).
- **End-effector control.** `EEFPoseController` defaults to portable IK (mink for one environment, PyRoki for batches). Use `solver="native"` to opt into Genesis IK with the same action contract. Native IK solves an open tree and does not enforce loop or tendon constraints on the controlled path. If clamped native IK stalls near a joint limit, it retries the failed rows from home. Named TCP offsets and selected arm joints are respected. With `physics_host=HostConfig(...)`, use `solver="portable"` on the client; a native request raises `IKUnavailableError`.
- **Sensors.** IMU is native. The Range node uses native `Lidar` (an alias for `Raycaster`) with the authored ray directions; it defaults to the derived raycast when the mount link has colliders, because the native probe cannot exclude its own mount. The `Contact` component defaults to the solver query. For ordinary rigid entities in scenes without slots or deformables, `Contact(..., native_force=True)` opts into `ContactForce` mapped from link to world coordinates; it costs extra work and still does not supply points. At 2,048 box/floor environments on an RTX PRO 6000 Blackwell Max-Q with Genesis 1.4.6, median synchronized step/read times were 1.13/0.28 ms (default), 1.88/0.57 ms (native), and 0.72 ms per step with no Contact component (five windows of 150 calls each). A standalone `sensor` native element with `type="contact_force"` reads the raw vector. The native `Contact` predicate is available as a `sensor` native element with `type="contact"` and `mount=[entity, link]`.
- **Shaft effort and tactile pressure.** `JointTorqueNode` uses the portable applied-actuator effort in Genesis; forcing its Genesis-native provider is refused. Read the separate shaft measurement as a raw `NativeElement` (`kind="sensor"`, data `{"type": "joint_torque", "entity": "arm", "joints": [...]}`) using `read_ground_truth()`. This is `joint_shaft_effort`, not `actuator_effort`. A Genesis 1.5.0 1.2 s sinusoidal probe (armature 0.5, damping 2, friction 0.5) differed by **6.01 Nm peak**, **5.45 Nm RMS**, or **254%** of peak commanded effort. `KinematicTaxel` is refused for the native pressure contract: it reported the same **93.92 Pa** for 0.2, 2 and 20 kg on 1.4.6; when last checked on 1.5.1, the sensor still used penetration and relative velocity, not the solver load. The derived `TactileNode` bins actual solver contact forces instead. Native range error was 0.12 µm on the analytic fixture. Force/torque remains a rigid-subtree estimate, not a native constraint-wrench readout; weld/loop, tendon or coupling cuts and unreported external forces or rigid-soft moments are not supported.
- **Deformable shading.** Genesis raster uses its native smooth normals for deformable surfaces by default. Set `render_options={"genesis": {"deformable_shading": "flat"}}` to keep visible faces. This changes RGB shading, not geometry, depth or labels. Nyx retains its native deformable appearance; its plugin does not consume the Genesis surface's smooth flag for those dynamic meshes, so flat mode is refused on scenes with deformables routed to Nyx. Madrona does not render deformable surfaces through this adapter.
- **Deformable state writes.** MPM checks that initially active particles fit the grid stencil; an empty emitter can be authored outside an explicit grid. With no active particles, empty emitter locations still size the automatic grid. A new host-sampled reset placement is checked before it is applied. Host writes that supply both positions and activity are checked together. For device writes and partial writes, move a particle into the valid stencil before activating it, and keep active writes inside the grid. Rod centreline writes must not coincide, double back, reverse a section by 180°, or invert the lifted tetrahedra. These inputs are not scanned on the device.
- **Park slots.** Genesis checks the 10 km collision and camera visibility envelope once at full build. After building, keep active bodies and camera frusta inside it and infinite planes horizontal and upward-facing. Native writes are not scanned after each tick or frame. Choose `mode="reload"` if the scene cannot stay in that envelope.
- **Checkpoints.** `native_state_space`, `native_state()` and `write_native_state()` expose one whole-batch rigid record, without slots. The loader checks the array schema, not native index contents, using the destination scene’s local Genesis record template. Checkpoint captures keep per-solver `modified` and `input_stale` flags on the host. Both are required. The caller must supply the same scene and backend. A fresh CPU or CUDA process can restore the same scene at the same batch width; the conformance fixture reproduced portable state, controller leaves, IMU and contact observations bitwise. Omit `mask` for Genesis L2: it accepts one whole-batch record, without inspecting a device mask. The destination prepares and caches its layout at full build. If the upstream export or layout is unsupported, only L2 is refused. Genesis can warn during the layout export about native sensors it does not serialize; the adapter leaves the warning visible and separately preserves managed samples. `state(include_native=True)` is the combined compatibility form; the separate packed MPM stress path is unchanged. The per-environment recording writer supports Genesis L2 only for `num_envs=1`. `save_native_checkpoint(path)` still writes a standalone Genesis `.gstraj` with no adapter state. Raw native sensor histories, recorders, and renderer state are not part of the L2 contract.
- Geometry scale accepts a positive scalar or equal XYZ triple, fixed at build; scale distributions are refused. It preserves density; `ObjectSpec.mass` sets the final mass in kilograms. Scaled joint defaults and named camera mounts use the selected choice’s scaled canonical frames, including in split and hosted rendering.

Genesis loads URDF + GLB exports, generated from the canonical IR (`asset_targets=("urdf+glb",)`), so it keeps the declared PBR channels on its rasterizer. An entity-wide `mesh_approximation` request is **mapped** to `FileMorph`: `mesh` disables convexification, `convex_hull` disables decomposition, and `convex_decomposition` decomposes when the hull differs from the mesh. `options={"mesh_collision": {...}}` can supply Genesis's `decompose_object_error_threshold`, `decompose_robot_error_threshold` or a `coacd_options` mapping for the decomposition path. Mixed or partly unspecified requests retain default cooking and report an approximation; the adapter does not change individual geoms through parser internals.

### Physics sharp bits

- **Loaded asset parity.** The contact-free Robot Soccer Kit and Talos friction controls were measured
  on Genesis 1.7.0 only. The audit checks the asset, pose, command, timestep and observed response before
  attributing a difference to the native solver. It does not change the world’s solver settings.

- **Partner contact.** The adapter requests padded contacts. Genesis 1.7 uses the device buffer capacity
  as the padded width instead of reading the maximum contact count on the host. The unpadded query
  still reads that count and synchronizes on CUDA.

## Rendering

| Variant | Outputs | Materials | Outputs on | Draws with |
| --- | --- | --- | --- | --- |
| `genesis.raster` (default) | RGB, separate debug RGB, metric optical-axis depth, geometric normals, entity, link and visual segmentation (plus semantic classes) | GLB base color, metallic / roughness, normal, occlusion and emission maps | CUDA or CPU | OpenGL / EGL GPU (verified); OSMesa CPU (not verified here) |
| `genesis.batch` | RGB, depth, geometric normals, entity/link/visual/class segmentation | Base color and albedo | CUDA | Madrona, NVIDIA CUDA (verified) |
| `genesis.nyx` | RGB, including Gaussian splats | Albedo, scalar roughness / metallic | Torch `cuda` (CUDA or ROCm) | Vulkan ray tracing; NVIDIA CUDA (verified), AMD ROCm/HIP (documented upstream, not verified here) |

Raster's OpenGL/EGL path is vendor-neutral, tested here on NVIDIA. AMD can use a compatible `libEGL`/OpenGL driver (e.g. Mesa exposing EGL device enumeration and platform-device support); no ROCm is needed for CPU-output raster. Genesis 1.7.0 `vis/rasterizer.py` selects the GL loader independently of the physics backend, in line with the [Rasterizer API](https://genesis-world.readthedocs.io/en/v1.4.5/api_reference/visualization/renderers/rasterizer.html) and [1.4.0 OSMesa release note](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.4.0) (#3302). Madrona remains NVIDIA-only: Genesis 1.7.0 `vis/batch_renderer.py` requires `gs.cuda`. The [BatchRenderer API](https://genesis-world.readthedocs.io/en/v1.4.5/api_reference/visualization/renderers/batch_renderer.html) requires `gs-madrona`; its [0.0.10 release notes](https://github.com/Genesis-Embodied-AI/gs-madrona/releases/tag/v0.0.10) describe CUDA external-memory interop, not HIP.

The Nyx SDK and plugin require a GPU PyTorch build and a Vulkan ray-tracing device; there is no CPU fallback. AMD additionally requires a ROCm-supported RDNA 2 or newer GPU, ROCm 6.x or 7.x PyTorch, and on Linux system `libdrm` and `libdrm_amdgpu`. The denoiser uses OIDN HIP on AMD. See Nyx's [GPU guide](https://genesis-embodied-ai.github.io/genesis-nyx/latest/user_guide/advanced/gpu_backends.html), [installation](https://genesis-embodied-ai.github.io/genesis-nyx/latest/user_guide/installation.html) and [changelog](https://genesis-embodied-ai.github.io/genesis-nyx/latest/user_guide/changelog.html). `render_options={"genesis": {"gpu_vendor": "amd"}}` (or `"nvidia"`) selects the vendor for the **whole scene**: the first Nyx camera's `NyxCameraOptions.gpu_vendor` configures the shared renderer. Leave it unset to follow the Genesis GPU (PyTorch's current GPU for CPU physics). Nyx reports its actual GPU in the image metadata, not the physics GPU. `render_path_verified` is false for AMD Nyx, and the BuildReport flags the unverified path. Selecting HIP interop for ROCm PyTorch does not set `gpu_vendor` on the SDK.

For software rasterization request `render_options={"genesis": {"graphics": "opengl-osmesa"}}` in a fresh process with `libOSMesa` installed. CPU output or CPU physics does not imply software rasterization. A requested path that cannot run raises an error.

- **Lighting.** Raster has up to four distant or point lights, a uniform dome, and a color background. Hard distant shadows work when every direct light is distant and requests them; the GL shadow switch is shared. Madrona batch supports distant, point and spot lights with shadows, but no adjustable dome or background. Madrona preserves the spot cutoff but not the authored smooth falloff. Nyx supports distant, point and spot lights and uniform or textured domes. Its dome illuminates the scene and is visible as the sky; it cannot be hidden or given an independent background, and dome occlusion remains on. The Nyx camera plugin does not accept area lights in its light dictionaries. Direct lights are shared across environments; only Nyx supports per-environment domes; use [ranked alternatives](../concepts/lighting-and-alternatives.md) to choose per variant.
- **Nyx visuals and domes.** Nyx uses a separate render copy, synchronized from canonical poses when drawing. For URDF and MJCF assets, it groups visuals by material in the link frame and exports each group as a separate visual on that link; the physics and raster/Madrona segmentation layouts are unchanged. Nyx maps HDRI lighting and the sky to the portable +X meridian and positive +Z yaw. Each row can have its own texture, yaw, tint and intensity. Equal textures share one cached file. For masked edits, set `runtime_control=True` on the dome and use `set_dome(mask=..., rotation=...)`. This replaces the SDK scene before the next capture; avoid changing the dome on every frame. Old Nyx HDR files and angles can be reused to keep the view along +X; other headings now follow the portable handedness.
- **Nyx optics.** Set `CameraSpec(..., optics=CameraOptics(exposure_ev100=9., f_stop=2., focus_distance=.5))`, then `world.render_pipeline.set_camera_optics("camera", focus_distance=1.)` to refocus at one metre without stepping. Optics are shared across environments, not cameras. Omitted setter arguments keep their values. Set `exposure_ev100=None` for scene exposure (one EV100 higher halves linear brightness). Set `f_stop=None, focus_distance=None` together for the default sharp image. Changing the aperture compensates shutter time to preserve brightness. `render_state()` and recordings include the current overrides.
- **Gaussian splats.** Use `SplatSpec` with standard 3DGS PLY or SPZ (v2 verified). The local asset and world pose use Z-up, with metres and wxyz quaternions. A cloud is shared across environments and Nyx cameras for the life of the build. Differing per-env poses are rejected; splats have no physics state or collisions. Nyx reads opacity logits and log-scales in 3DGS PLY and evaluates authored SH colors (degrees 0, 1 and 3 verified).
- **Backdrops.** All three variants can draw ranked mesh backdrops without adding physics or state. Nyx can draw ranked PLY or SPZ splats as a backdrop; choose a mesh or no backdrop as a fallback for other variants.
- **Materials.** Each routed variant resolves authored and replacement channels before import. Reports distinguish lossless packing, texture averages, baked occlusion, opt-in emission baking and dropped channels. The raster GLB path restores texcoords even for an occlusion-only map. See [asset overrides](../guides/asset-overrides.md).
- **Raster color.** Genesis 1.7’s `ext/pyrender/shaders/mesh.frag` encodes final RGB with the IEC sRGB transfer function. The shader decodes the product of the base color factor and texture as sRGB, so the adapter encodes linear factors before drawing. It does not apply an extra correction to the rendered image.
- Raster and batch map rendered depth misses to `+inf`; unrendered observation rows are `NaN`. Camera-space geometric normals are reconstructed from neighboring depth rays. Planar interiors agree within depth precision; silhouettes may return `NaN` or combine adjacent faces, and metadata reports this approximation.
- Raster and batch support entity, link and visual IDs, and semantic classes derived from link or visual IDs. Nyx supplies RGB only.
  A mixed-level Madrona camera batch maps native geom hits per camera without an extra render.
- For Nyx RGB with depth or segmentation, route those outputs to `genesis.raster` in `CameraSpec.outputs`. Those passes omit splats (`includes_splats=False` in metadata), and splat-free depth is not valid for the core debug overlay in a scene with splats.
- For throughput, route all outputs to `genesis.batch` explicitly: the full-PBR raster variant renders environments one by one (its grid mode is one shared viewpoint, not independent cameras), and nothing silently downgrades `genesis.raster` materials. Madrona needs equal native render sizes within a scene and renders the full native batch before masks apply.
- **Batch and Nyx calibration.** Pixel centres have integer coordinates. With square pixels and the principal point at `((w-1)/2, (h-1)/2)`, both use the requested size directly. Other integer or half-integer principal points use an exact crop: `(w/2, h/2)` needs one extra row and column. If Madrona cameras require different canvas parities, the batch uses a shared odd canvas and doubles the sampling rate of cameras that need an even dimension. For other intrinsics, the adapter supersamples and selects the nearest native ray, within 0.25 output pixels per axis. Nyx keeps the effective 24 mm sensor height after cropping.
- **Raster calibration.** OpenCV rays use integer pixel centres. Last checked on Genesis 1.5 with NVIDIA EGL: single-sample depth and IDs sample at `(0.5, 0.5)` from the pixel corner. Depth captured with 4× multisampled RGB instead resolves at `(0.375, 0.875)`. The adapter reads `GL_SAMPLES` from the bound framebuffer and shifts the principal point only for 4× draws, keeping depth and IDs aligned even when Genesis disables MSAA under pytest. In that multisampled pass RGB coverage is centred `(+0.125, −0.375)` pixels from the depth sample; RGB-only draws are centred. `Camera.render(antialiasing=False)` does not disable raster MSAA. Sample positions can depend on the GL driver. The 640×360 tilted-plate test requires less than 0.1 mm plane error at 1 m; depth-buffer precision also depends on the clip planes and distance.
- The mask selects the returned rows; the native renderer may still render the full camera batch.
- Segmentation ids are stable within a scene, with names in the output metadata.
  A supplied render asset with no canonical correspondence for its visual geoms cannot provide `seg_visual`.
- `genesis.raster` has a separate native `rgb_debug` pass (`Scene.add_camera(debug=True)`). Drawings are depth-tested and row masks do not change clean RGB. The adapter sets row-local marker transforms and draws the batch once. Unqualified debug follows the `rgb` variant: Madrona or Nyx uses the core overlay when valid RGB and depth are routed, otherwise the request is refused. Route `rgb_debug` to `"overlay"` for the core depth-tested overlay with RGB and depth inputs. Madrona and Nyx do not offer this native raster marker pass.
- As a separate renderer for another backend's physics, Genesis updates each visual link from the synced canonical link poses; it does not re-simulate. A scene with no Genesis camera requests exports no visuals.

## Startup and performance

The first build for a new kernel configuration can take minutes. [Startup and performance](genesis/performance.md) covers how to keep the kernel cache, and the measurements:

- <span id="kernel-cache-and-startup"></span>[Kernel cache and startup](genesis/performance.md#kernel-cache-and-startup)
- <span id="historical-startup-benchmark-rtx-3080-genesis-146"></span>[Historical startup benchmark: RTX 3080, Genesis 1.4.6](genesis/performance.md#historical-startup-benchmark-rtx-3080-genesis-146)
- <span id="measurements"></span>[Measurements](genesis/performance.md#measurements)
- <span id="million-gaussian-nyx-benchmark"></span>[Million-Gaussian Nyx benchmark](genesis/performance.md#million-gaussian-nyx-benchmark)
- <span id="segmentation-lookup-cost"></span>[Segmentation lookup cost](genesis/performance.md#segmentation-lookup-cost)
- <span id="runtime-edits-and-batch-memory"></span>[Runtime edits and batch memory](genesis/performance.md#runtime-edits-and-batch-memory)

## Conformance

```bash
CUDA_VISIBLE_DEVICES=0 pytest packages/unienv-sim-genesis/tests        # backend-specific regressions
CUDA_VISIBLE_DEVICES=0 pytest --pyargs unienv_sim.conformance --backend genesis --report genesis.json
```

`UNIENV_GENESIS_TEST_DEVICE=cpu` runs the backend-specific suite on CPU. See the [support matrix](support-matrix.md#genesis) for the latest report.

## Deformables and particles

Genesis builds cloth and volumes directly from `PBDClothDescription` and
`FEMEntityDescription`, without remeshing canonical triangles or tetrahedra.
It also preserves the fixed indices of liquid, granular, snow and elastoplastic particle slots. PBD
cloth, elastic FEM volumes and approximated FEM rod beams support rigid-link
attachments. PBD and MPM also attach particle slots to rigid links (kinematic
mapping and compliant approximation, respectively). The legacy coupler handles
two-way rigid contact by default. Opt into volume self-contact with `sap_self_contact=True`
in the Genesis adapter options and `self_collision=True` on every volume. SAP is
scene-wide, runs in fp32, and requires implicit FEM, interior tetrahedral vertices,
and a rigid-plus-volume scene without gradients. It does not opt in automatically.
FEM cloth via IPC and one-way coupling are not offered. Non-rigid masked reset now
uses native `Scene.reset(envs_idx=...)`; the optional MPM stress packet still supports
masked writes during same-model replay.

Raster renders cloth, volume and reconstructed particle surfaces with depth and
semantic IDs. Nyx renders RGB for cloth, volume and SPH/MPM reconstructions;
Madrona remains rigid-only. See the [calibration and performance measurements](../design/genesis-deformables.md)
and `packages/unienv-sim-genesis/DEFORMABLES.md` for solver options and limitations.


## Upstream refusal evidence

The supported series is 1.7.x, but the following evidence was last checked on `genesis-world==1.5.1` (Quadrants 1.5.0, Madrona
0.0.10, Nyx SDK and plugin 0.1.12). We compared the
[latest docs](https://genesis-world.readthedocs.io/en/latest/) against
the installed code and GitHub release changelogs for
[1.4.0](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.4.0),
[1.4.6](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.4.6),
[1.4.7](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.4.7),
[1.5.0](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.5.0) and
[1.5.1](https://github.com/Genesis-Embodied-AI/genesis-world/releases/tag/v1.5.1).
Genesis publishes changes in GitHub release bodies (no separate `CHANGELOG.md`
was found in those engine/docs trees). In the table, "installed" means those versions.

| Retained constraint | Documentation / changelog vs installed source |
| --- | --- |
| SAP volume self-contact is opt-in | The [SAP guide](https://genesis-world.readthedocs.io/en/latest/user_guide/physics/coupling/sap_coupler.html) and installed `SAPCoupler` limit it to rigid and implicit FEM without gradients. 1.4.7 #3762 added fp32; 1.5.1 needs interior vertices for a hydroelastic pressure field; all-boundary tetrahedra have zero pressure everywhere. SAP allows no terrain and at most one fixed, upward-facing plane. The adapter does not change the canonical mesh or apply a scene-wide flag to a subset of volumes. |
| No native L2 mask | `Scene.reset(state, envs_idx)` restores selected rigid integration and warm starts, but restarts the global cursor and replaces the initial state used by later plain resets. `get_links_net_contact_force()` returns `None` for the entire scene after a write until the next step ([#3863](https://github.com/Genesis-Embodied-AI/genesis-world/pull/3863)). In the four-row CPU/CUDA probe, reconstructing per-row model parameters and clocks gave 20 bitwise subsequent steps but immediate selected contact force differed by 23.88 N; zero-filling the missing solve lost up to 68.60 N on unselected rows. Use portable masked state or a whole-batch L2 packet for exact last-solve observations. |
| SPH attachments / nonportable coupling | The [coupling guide](https://genesis-world.readthedocs.io/en/latest/user_guide/physics/coupling/index.html) describes interactions, not SPH link bindings. Installed `SPHEntity` has no link attachment API; 1.4.6 #3679 and 1.4.7 #3752/#3775 describe MPM attachment fixes, while the SPH notes describe contact and pressure fixes. The [IPC guide](https://genesis-world.readthedocs.io/en/latest/user_guide/physics/coupling/ipc_coupler.html) describes its solver-owned coupling; installed 1.5.1 IPC rejects FEM vertex constraints, and the masked-teleport probe did not preserve the written pose (see the deformables notes). |
| Spatial/passive tendons, sampled restitution, joint reaction wrench | The joints/actuator and [contact sensing](https://genesis-world.readthedocs.io/en/latest/api_reference/engine/sensors/contact.html) guides and changelogs through 1.5.1 describe equality constraints and shaft effort, not spatial routing, passive tendon dynamics or a cut wrench. Installed `utils/mjcf.py`, `JointTorqueSensor` and `Rigid.coup_restitution` confirm these boundaries: the last is a build-time nonrigid-coupling coefficient. |
| No masked slot reload or collider toggle | The Genesis [configuration guide](https://genesis-world.readthedocs.io/en/latest/user_guide/configuration/index.html) and the 1.4.4/1.4.7 release notes describe heterogeneous build-time properties and later entity specs, not row-scoped replacement of those assignments. Installed 1.5.1 `RigidEntity` has batch property setters but no masked geometry/filter reassignment; park/reload retain their existing constraints. |
| No one-way portable deformable coupling; no Madrona soft surfaces or Nyx PBD liquid surface | The [coupling guide](https://genesis-world.readthedocs.io/en/latest/user_guide/physics/coupling/index.html), BatchRenderer/Nyx guides and 1.4.6–1.5.1 release notes do not add these paths. Installed `LegacyCouplerOptions.rigid_{pbd,fem,mpm,sph}` controls participation by solver pair, not one-way force. Genesis 1.5.1 `vis/batch_renderer.py` gathers rigid geometry only; the 0.1.12 Nyx plugin's recon slots are MPM and SPH only. |
| Per-row lights and splat poses; Madrona rebuild with a live EGL context | Genesis [lights](https://genesis-world.readthedocs.io/en/latest/api_reference/visualization/lights.html), [BatchRenderer](https://genesis-world.readthedocs.io/en/latest/api_reference/visualization/renderers/batch_renderer.html) and the [Nyx changelog (0.1.9 / 0.1.10)](https://github.com/Genesis-Embodied-AI/genesis-nyx/blob/main/docs/source/user_guide/changelog.md) describe scene lights and batched cameras, not row-specific lights, field instances or isolated Madrona live updates. Installed `VisOptions.lights`, Madrona `BatchRenderer` and Nyx scene light fields are scene-wide. The EGL coexistence probe is specific to the installed builds (`EGL_NOT_INITIALIZED` in the 1.5.0 public destroy/rebuild probe). |
| Native collision-only Range on a colliding mount | The [Raycaster API](https://genesis-world.readthedocs.io/en/latest/api_reference/engine/sensors/raycaster.html) and 1.4.6 raycast changes do not expose an exclusion for its own link. Installed `gs.sensors.Raycaster` has no link-exclusion field and can include opted-in visual raycasting. The portable derived path remains available. |
| Live visual material variants and newer raster APIs | The [texture guide](https://genesis-world.readthedocs.io/en/latest/user_guide/rendering/surfaces_textures.html) and 1.5.0 #3828 describe `DynamicTexture`, present in installed `options/textures.py`. Native masked visuals work in raster; Nyx 0.1.12 also imports per-environment dynamic texture layers. Portable authoring, recording and memory limits are a follow-up: checkpoints do not retain runtime pixels or selected variants. The latest [camera guide](https://genesis-world.readthedocs.io/en/latest/user_guide/rendering/cameras.html) describes raster `FisheyeLens`, now released alongside spot lights and direct `Surface` normal and occlusion maps. The adapter still uses calibrated pinhole projections, its declared light types and GLB channel transport. |
