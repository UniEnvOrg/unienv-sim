# UniEnv Sim — MuJoCo CPU

Install `unienv-sim-mujoco[sim]` to run the plugin. The entry point is
lightweight; discovery does not import MuJoCo or initialize a graphics context.

```python
from unienv_sim import Asset, RobotSpec, SceneSpec, make_world

scene = SceneSpec(.02, robots=[RobotSpec("arm", Asset.load("arm.xml"))])
world = make_world(scene, physics="mujoco", num_envs=256, render_options={"mujoco": {"render_gpu": 0}})
world.reload(seed=14)
world.reload_stage2()
world.after_reload()
world.step()
print(world.state()["arm"]["joint_pos"])
world.close()
```

## Physics

Multi-env stepping uses MuJoCo's persistent native `mujoco.batch.Batch`,
including its C++ worker pool and batched array views. `threads` overrides the
automatic count (roughly one worker per 8 rows up to 64 and the process's CPU
affinity). Other options: `timestep`, `substeps`, `iterations`, `integrator`
(default `implicitfast`), `cone`, `impratio`. Physics step times substeps must
divide the control period. Put these settings under `adapter`, for example
`PhysicsSpec(backends={"mujoco": {"adapter": {"timestep": 0.002}}})`.

- The native Batch shares one model, expanding only fields that need per-row
  values. Mass edits scale inertia and recompute the selected rows' constants.
  Portable restitution in `[0, 1)` maps to direct `solref` at the physics substep
  with stiff `solimp`. The component does not override authored direct solref
  or friction/restitution on explicit pairs. Reads and writes use packed masked rows.
- Park slots use row-local collision-mask fields. Parked geoms
  have **both** `contype` and `conaffinity` zero, even if manually moved into
  overlap; they are also frozen, spaced apart and hidden. Explicit MJCF
  `<pair>` elements bypass those masks, so a negative per-row `pair_margin`
  disables their constraints if either endpoint is parked. Reload slots compile only the selected variant. Masked reloads
  retain the selected compiled variant and redraw only selected rows. Native
  heterogeneous slots require a full rebuild.
- `world.native_batch` is the live batch handle (when batched).
  `world.native_snapshot(row)` returns a detached effective `(MjModel, MjData)`
  without leaving native Batch. `world.native_model(row)` returns the effective
  model (detached in Batch mode). Accessing legacy `world.native` exposes mutable
  data and warns before switching to per-row stepping until full reload. Use
  `world.native_model(row)` with the corresponding live `MjData` in that mode.
  With caller-owned models installed through `native_batch.set_models(...)`,
  Batch rejects row edits that require expansion. Legacy mode retains the
  models: row edits mutate an unshared caller model in place, or copy it first
  if it is shared. Native handles must not be mutated concurrently with simulation.
- Same-binary, same-CPU replay from a clean reset is bitwise for the supported
  features; there is no native RNG to seed. Portable L0/L1 checkpoints do not
  promise a bitwise solver restart. Fixed roots cannot take nonzero twist.
  Uniform scale and native rod/cloth/volume flexes are supported; nonuniform
  scaling, particles and native-only actuator transmissions are not portable. On
  supplied MJCF with multiple joints on one body, virtual intermediate links
  have FK poses but no native body ID (`-1`).

## Rendering

- `mujoco.gl` is classic OpenGL. Set `MUJOCO_GL=egl` **before importing MuJoCo**
  on a headless host. `mujoco.filament` uses headless Vulkan.
- `render_options["mujoco"]["render_gpu"]` accepts a Linux NVIDIA device index (such as `0`), `"auto"`
  (default), or `"system"` (respect the installed loader selection). Set it
  in `make_world(..., options={"adapter": {"render_gpu": 0}})`, or in
  `scene.physics.backends["mujoco"]["adapter"]` when MuJoCo renders another
  backend's physics. Auto prefers NVIDIA GPU
  0 (the first numeric `CUDA_VISIBLE_DEVICES` entry for EGL) when the NVIDIA
  manifests are available and no EGL/Vulkan device override is set. Explicit selection uses NVIDIA EGL and an isolated Vulkan device;
  it fails rather than silently accepting software or a different GPU. EGL
  device selection is process-wide. The output schema reports the graphics
  API, device and vendor/index where available. With a system Vulkan setup
  exposing several adapters, MuJoCo does not report which adapter was chosen.
- Both variants produce RGB, metric optical-axis depth and semantic
  segmentation. `normals` reconstructs **geometric** normals from depth in
  OpenCV camera axes, facing the camera; background and invalid derivatives
  are NaN. These are not normal-map/shading normals. RGB debug drawing is a
  separate pass; meshes are wireframe and text labels require classic GL.
- **Lighting:** Both variants support distant, point and spot lights, a color
  or texture skybox, and per-environment light, dome and background draws.
  Classic has a uniform ambient dome and 7 direct light slots (the 8th is
  reserved for ambient); point lights do not cast classic shadows. Filament
  also provides textured image-based lighting and uses a conservative
  4-light limit. The adapter uploads a linear RGBA16F KTX image light with
  diffuse spherical harmonics and GGX-filtered reflection mip levels. Its
  mirror level retains bright HDRI peaks without quantizing the ambient sky
  to black. For enclosed cosine panels (including rect/disk fallbacks),
  Filament estimates the illuminated area and sky
  visibility with MuJoCo rays, and adds a diffuse return to the image light
  assuming 18% mean reflectance. This is a scene-wide approximation, not
  per-surface global illumination. Explicit `dome.cast_shadows=False` keeps
  the dome unoccluded. A `Background` never lights geometry.
  Use `Alternatives[Lighting]` to choose per variant; inspect the pipeline's
  `lighting_report()` or RGB metadata for any fallback.
  Runtime camera poses and per-environment light and dome values apply on the
  next render, in both variants. `output_metadata(camera, "rgb", mask=...)`
  exposes the realized rigs and per-row fallbacks in `lighting_dispositions`.
- `VisualMaterials.set_material(entity, geom, {"base_color": rgba}, mask=...)`
  changes RGBA for selected rows on either variant without changing the physics
  asset. Texture and other material edits still require a rebuild.

## Local solver checkpoints

`packet = world.native_state(mask=mask)` captures packed native state. Restore
with `world.write_native_state(packet, mask=mask)`; the packet contains only the
selected rows. It includes `mjSTATE_INTEGRATION`, row-local model parameters,
parking state and last-solve inputs for the declared sensors. Use the same scene
and backend. There is no model-identity check. Plugin-owned memory, sleeping,
rendering and episode clocks are not included. See [Validation](VALIDATION.md).

## Verification on MuJoCo 4.0.1

The initial corpus smoke built two environments and stepped ten times per
asset: 16/16 Menagerie models with supplied MJCF and 15/16 using generated
MJCF (Stretch's generated export had a too-small mesh volume; use
`Asset.load({"*": path})` for its supplied MJCF). A sample of 240 MuJoCo
Scanned Objects passed with supplied files. Two separate 16-object scenes
passed with different assets composed into one model. These checks are not
exhaustive asset parity or controller-stability tests.

Reproduce the current benchmark from the worktree:

```sh
MUJOCO_GL=egl python packages/unienv-sim-mujoco/benchmarks/batch_and_render.py \
  --asset ~/.cache/unienv_sim/corpus/mujoco_menagerie/franka_fr3/fr3.xml --gpu 0
```

On a 72-logical-CPU Xeon Gold 6154 with an RTX PRO 6000, FR3 results for
2 ms native steps were:

| Envs | Workers | `step()` batch/s | `step()` env-steps/s | `step()` + `state()` batch/s |
|---:|---:|---:|---:|---:|
| 1 | 1 | 72,488 | 72,488 | 6,470 |
| 16 | 1 | 5,346 | 85,532 | 3,143 |
| 256 | 16 | 3,759 | 962,294 | 1,064 |
| 1024 | 16 | 823 | 843,164 | 283 |

Warmed 320×240 RGB+depth+link segmentation on GPU 0 took **1.8 ms** on classic GL,
**12.9 ms** on Filament, or **5.4 ms** with Filament RGB and classic GL
geometry. Classic combines depth and segmentation in one draw. Filament
shares a tiled RGB/segmentation read but MuJoCo 4.0.1 allows only one read per render
submission, so full-precision depth still requires a separate submission.
These are measurements, not guarantees; throughput changes with scene
complexity and enabled observations.

## Segmentation lookup cost

Median microseconds for **one** visual-to-link gather on a Xeon Gold 6154 (NumPy, CPU wall time). Each case
uses the renderer's warmed `int32` frame, 10 warm-ups and 60 samples in a
separate benchmark process. The measurement excludes native rendering, ID
packing/readback, transfers and lookup-table creation; it is not frame latency.

| Renderer | 1 env, 320×240 | 1 env, 640×480 | 64 envs, 320×240 | 64 envs, 640×480 |
| --- | ---: | ---: | ---: | ---: |
| `mujoco.filament` | 322.9 | 669.0 | 12,513.7 | 63,582.9 |
| `mujoco.gl` | 185.7 | 669.1 | 12,615.8 | 63,744.7 |

To reproduce from the repository root (in the simulator environment):

```bash
CUDA_VISIBLE_DEVICES=0 MUJOCO_GL=egl python scripts/benchmark_segmentation.py mujoco.filament
```
