# MuJoCo Warp

For native settings, see the generated [MuJoCo Warp](native-options/mjwarp.md) option reference.

`unienv-sim-mjwarp` runs [MuJoCo Warp](https://github.com/google-deepmind/mujoco_warp) on NVIDIA GPUs: one native model simulating every environment (`nworld = num_envs`), with a batched ray tracer for cameras. It shares the MuJoCo backend's scene assembly and MJCF exports (the `mujoco` asset family), so assets supplied for `mujoco` are used here too.

```bash
pip install -e "packages/unienv-sim-mjwarp[sim]"   # matched MuJoCo + MuJoCo Warp, warp-lang, torch
```

Use matching MuJoCo and MuJoCo Warp major.minor versions (`>=4.1.0,<4.3`), `warp-lang>=1.19.0,<1.21` and CUDA PyTorch. The tested pairs use Warp 1.19.0 with 4.1.0 and Warp 1.20.0 with 4.2.0. Without the `sim` extra the package is enough for discovery. No OpenGL context is used. The backend returns **PyTorch tensors on its CUDA device**; write tasks with the world's array backend (`self.backend` in a node).

<!-- generated sharp bits -->

## The Getting Started scene on MuJoCo Warp

```python
--8<-- "examples/first_scene_mjwarp.py"
```

Output:

```text
Tensor cuda:0
cube start: [[0.439 0.155 0.3  ]
 [0.538 0.174 0.3  ]]
cube end:   [[0.439 0.155 0.025]
 [0.538 0.174 0.025]]
success:    [ True  True]
torch.Size([2, 240, 320, 3]) mjwarp.raytrace
```

The cube starts where it did on MuJoCo: scene draws come from the core's per-environment streams, not the backend, so the same seed gives the same scene on every backend.

## Physics

- `step` (with all substeps, body poses and net contact forces) and the native reset run as CUDA graphs. For repeated scene editing or render-only inspection, `options={"adapter": {"defer_step_graph": True}}` defers capture of the step graph until the first `step()` after each full build. It reduces build latency at the cost of a slower first step; pose and reset graphs are still captured during the build. Masks are `(N,)` boolean arrays; selected rows are packed in environment order.
- `world.tensor(name)` gives zero-copy, **live** PyTorch views of native buffers for extensions; they are not snapshots. Use `write_state` to set canonical state and refresh derived poses. Use a world on one ordered CUDA stream at a time.
- Options: `timestep`, `substeps`, `iterations`, `integrator`, `cone`, `impratio`, and the MJWarp buffer capacities `nconmax`, `nccdmax`, `njmax`, `njmax_nnz`. See [solver capacity and overflow](#solver-capacity-and-overflow).
- **Randomization and determinism.** Scene draws are the core's, per environment. MJWarp exposes no seeded RNG (`seeding="none"`) and offers no determinism guarantee (`deterministic="none"`).
- **Components.** `Contact`, and `BodyProperties` with per-environment mass (scaling inertia and recomputing derived constants), sliding friction and restitution (direct `solref` at the physics substep; rebound still depends on solver and contact geometry). Per-body friction and restitution need contact geoms with a uniform scalar value and no overriding explicit contact pairs.
- **Object scale.** The shared MuJoCo build path supports one positive uniform `ObjectSpec.scale` per object or slot choice, with the same density and mass semantics. Geometry is shared across environments; scale variation per row is not supported.
- **Overrides.** Native `LinkPose` and `JointState` nodes read straight from the GPU arrays; constructing the generic nodes returns them automatically (`impl="generic"` forces the generic ones).
- **Slots.** `park` (default), [native rigid slots](#native-rigid-slots) and batch-wide `reload`. Masked reload retains the compiled topology and redraws only selected rows. Parked variants are frozen and hidden from rays. A per-world negative geom margin excludes ordinary contacts in addition to spatial separation; contact planes in the scene no longer need fixed +Z normals. Keep parked poses within the margin’s effective range (ordinary metre-scale scenes), and avoid infinite planes in a parked variant. Explicit pairs get a per-world negative `pair_margin` if either endpoint is parked. The authored margin returns when both are active.
- **Deformables.** Native CUDA flex rods, cloth and volumes share the [MuJoCo topology and material rules](mujoco.md#physics). Link attachments, cloth self-collision, masked reset and batched `vertex_pos` / `vertex_vel` are supported. The ray tracer refits its BVH to canonical vertices and produces surface labels in fused and split rendering.
- Not declared: particles, one-way deformable coupling, native IK. Some native actuators (site or thruster transmissions) can run in the native model without a canonical scalar-joint target in the IR.

`native_state(mask=...)` captures integration state, row-local model parameters
and the last-solve inputs for declared sensors. Restore with
`write_native_state(packet, mask=...)`; the packet contains only selected rows.
The caller must use the same scene and backend. Contact solves have no cross-run
bitwise guarantee.

Portable scalar metallic and roughness map to the ray tracer's Phong specular and shininess. Plain base-color materials use the same mapping with portable defaults (metallic 0, roughness 1), so they do not inherit MJCF's glossy defaults. Native MJCF materials keep their authored settings. Emission uses the peak RGB factor times the material's base color (an approximation, not independent colored emission). Opt-in emissive texture baking still works. The renderer does not use reflectance or evaluate full normal/ORM shading.

Native MJCF with consecutive cylinder idlers, spools, or pull-only cables
(`springlength="0 L"`) with damping or stiffness that can push is refused during model build on the standalone 4.1.0 wheel.
Use MuJoCo or MJX for these tendons; ordinary spatial tendons remain available.

### Native rigid slots

`ObjectSlot("target", choices=[mug, box, bottle], mode="native")` keeps one simulated free body
per slot instead of one per choice. Use it when many choices would otherwise leave most of the
solver's degrees of freedom parked. Each choice must be one free rigid link with finite primitive
or mesh geometry, no joints, actuators, tendons or equalities. A choice has one fixed scale across
environments; different choices can use different scales. Mass, friction and restitution can vary by row.

The batch shares a set of geom rows grouped by type, collision masks and other non-batched fields.
Each environment selects the compiled shapes, material and inertia of its own choice. Unused shapes
are hidden and excluded from collisions. The shared-slot state and mask rules are the same as for
`park`, including `choice=-1` when `allow_empty=True`. A choice write launches the switch and a
batch-wide update of derived constants; a pose-only write does not. Runtime body-property edits
survive writes of the same choice, **not** a change of choice or an episode reset. Returning to an
object restores this episode's sampled properties. Native checkpoints also restore the live edits.

Use `park` instead if an explicit contact pair touches a choice, or the scene uses density or
viscosity and a choice (including empty) would leave an unused fluid ellipsoid. The CPU MuJoCo
sidecar cannot represent these per-world geometry changes. The MJWarp ray tracer, contact-pair
names and geometric Range follow the selected choice.

### Solved geom pairs

Set `SceneSpec.contact_pairs=ContactPairsSpec(capacity=512, union=True)` before
building to identify contacts by `(entity, link, collision geom)`. Read
`r = world.contact_pairs()` once per control tick. Use `world.contact_pair_names`
to decode `r.a` and `r.b`. Results are owned CUDA tensors, not live solver views.
See the [shared field and reset contract](../concepts/nodes-and-components.md#solved-geom-pairs).

- `r.normal_force` is in **newtons**: for the last solve, sum the absolute
  contact-frame normal components of all active contact points for that
  canonical pair. It is not a vector sum, impulse or time average. Contacts
  refer to the start of the last physics substep, before integration.
- `r.union.normal_force` is the **maximum** of those per-solve sums since clear.
  It need not come from the substep with the minimum distance. Both ordinary
  and scheduled CUDA graphs accumulate every substep. A read clears the union
  unless you pass `clear_union=False`. With `union_forces=False` the union's
  populated forces are NaN; the solved snapshot still has forces.
- Use `union=False` if only the last solve matters. This defers point and force
  reduction until a read or a state change that could discard the snapshot.
  Transient contacts are not retained. With the default `contact_pairs=None`
  there is no pair collection.
- `world.contact_pairs(refresh="collision")` runs position forward on scratch
  data using current poses and the live batched model, including after masked
  writes or resets. It returns `solved=False` and NaN forces without advancing
  the simulation or consuming the solved snapshot, warning bits or union.

Pair overflow is independent of the solver's `overflow` option below. Check
`overflow` (canonical pair budget) and `native_overflow` (native limits) on
both tables. Pair reads separate `ITERATIONS` and `LS_ITERATIONS` into solver
warnings, not capacity overflow. Pair capacity warnings appear at the next full
reset, full reload or close. Masked resets defer these warnings to avoid a
host sync. With `debug=True`, checks also run on reads and masked resets.

### CPU MuJoCo sidecar

For a local, compiled physics world, query or dry-run one environment without
advancing the GPU simulation:

```python
import mujoco

sidecar = world.mujoco_sidecar()
model, data = sidecar.sync(0)  # row 0, including mj_forward
mujoco.mj_step(model, data)    # CPU preview only
```

`sync(i)` waits for the caller's CUDA stream and copies the selected row's
integration state, including controls, forces, mocap, equalities, history and
warm start. Use `forward=False` (or `None`) for the copy alone, `"position"`
for `mj_fwdPosition`, or `True` (default) / `"full"` for `mj_forward`.
Contacts are recomputed at the **integrated** pose, not copied from the last
solved substep. CPU numerics and collision detection can differ from MJWarp;
CPU stepping does not run adapter callbacks or a scheduled target sequence.

Treat `model` as **read-only**: it is the exact compiled `world.host_model`,
not a copy. All rows share a single scratch `MjData`; the next sync overwrites
its integration state. Reacquire the sidecar after a rebuild. A row with
per-world model values different from the template (for example randomized
mass, friction or parking margins) raises `ValueError` listing those fields.

### Solver capacity and overflow

For rigid scenes the adapter budgets `min(256, max(128, 2 * count))` contacts per world,
where `count` is the number of moving collidable geoms. The largest contact dimension
`cmax` among collidable geoms and explicit pairs costs `cmax` rows with an elliptic cone
or `max(1, 2 * (cmax - 1))` with a pyramidal cone. The constraint budget adds joint and
tendon limits, friction loss and equality rows. Neither budget goes below the initial
host count. Sparse Jacobians get `njmax * min(nv, max_efc_J_rownnz)` nonzeros.

These are estimates, not bounds. GPU measurements at N=1, seed 0, 1,000 steps of 2 ms
from the home pose, sparse Jacobians, showed no overflow:

| Scene | Moving geoms | Contacts: peak / budget | Constraint rows: peak / budget |
| --- | ---: | ---: | ---: |
| FR3 + Franka Hand 0.2.1, grasp one of four blocks, pyramidal | 24 | 48 / 128 (2.67×) | 200 / 529 (2.65×) |
| FR3 + Dex3 Right 0.1.1, sweep eight blocks, elliptic | 23 | 42 / 128 (3.05×) | 144 / 412 (2.86×) |

Setting **any** of `nconmax`, `nccdmax`, `njmax`, `njmax_nnz` disables automatic sizing;
MJWarp supplies any omitted capacities. Flex, height-field and SDF scenes also use native
sizing unless overridden. Inspect `world.build_report()["native_options"]["physics"]["effective"]["solver_capacity"]`
for the mode, capacities, automatic inputs and native `warn_overflow` mask.

Overflow can drop contacts or constraints. The default `overflow="native"` keeps
MJWarp's device prints and propagates native exceptions unchanged. The adapter does
not copy overflow flags to the host at reset, reload or close.

Set `options={"adapter": {"overflow": "raise"}}` to check at those boundaries and
raise `UnienvSimError` with flag names, world indices and sizing suggestions. Use
`"warn"` for one Python warning per build instead. Both keep the device prints.
MJWarp 4.1 retains flags until reset. A partial reset checks only the selected worlds
before clearing them; other worlds keep their flags. Neither mode synchronizes `step()`.

`debug_checks=True` checks overflow on `state()` reads and raises even in `"native"`
mode. `"warn"` still warns once per build. `"ignore"` suppresses both Python and
device solver notifications, not the debug finite-state check or warnings from
explicit `contact_pairs()` reads.

## Rendering

The default variant is `mjwarp.raytrace` (fused by default; also usable as a separate renderer for another backend's physics). It returns CUDA arrays and draws through Warp on NVIDIA CUDA (verified); the ROCm Warp build does not supply the required texture path:

- HWC `uint8` RGB, optical-axis `float32` depth in metres (the camera's `far` on a miss), and `int32` entity, link, visual or semantic-class segmentation (0 for background). Masked ray batches compact rows for rigid and flex scenes. Camera-facing normals are derived from depth. `VisualMaterials` supports row-local base RGBA on ordinary rigid entities. Pinhole and equidistant cameras may be mounted on links or sites. On `mjwarp.raytrace`, equidistant cameras use the [cubemap fallback](../concepts/worlds-and-renderers.md#camera-conventions) with device-side remapping; their misses are +∞ for depth and range. The ray tracer clips at the authored near and far planes; cameras with different planes are grouped into separate native render contexts.
- Native Phong shading with base color plus one texture, not PBR; texture opacity is not used. Native procedural textures need a verbatim MJCF source (`Asset.load({"mujoco": path}, canonical="mujoco")`), since the IR cannot round-trip them.
- **Lighting.** Distant, point and spot lights with hard shadows, and a uniform dome, can vary per environment. A color or texture `Background` uses a shared skybox and never illuminates geometry. Textured domes and area lights use [reported fallbacks](../concepts/lighting-and-alternatives.md).
- **Gaussian splats.** `SplatSpec` accepts standard 3DGS PLY files (positions, log-scales, wxyz rotations, opacity logits and DC color; not USD or higher-order spherical harmonics). RGB compositing and occlusion use the full batch; depth is reported at the opacity cutoff. Composition refuses segmentation on a splat route; native IDs cannot label splats. RGB metadata reports higher-order SH reduction to DC color as `approximated`. Splat transforms and skyboxes are fixed at full reload.
- Debug drawing uses the core's depth-tested overlay; there is no native debug pass.

### Experimental: `mjwarp.optix`

Use a separate Python 3.12 environment on an OptiX-capable NVIDIA GPU (tested with driver 595.99).
With the core and MuJoCo adapter installed in that environment:

```bash
micromamba create -y -n unienv-sim-mjwarp-optix --clone unienv-sim-mujoco-next
micromamba run -n unienv-sim-mjwarp-optix python -m pip install -e packages/unienv-sim -e packages/unienv-sim-mujoco -e 'packages/unienv-sim-mjwarp[sim,optix]'
```

The extras require `warp-lang>=1.19.0,<1.21` and `warp-optix>=0.3.2,<0.3.4`. With MuJoCo Warp 4.1.0 we tested Warp 1.19.0 with warp-optix 0.3.2 and Warp 1.20.1 with warp-optix 0.3.3. If the environment manager only clones conda packages, install the same CUDA PyTorch wheel and core dependencies as in the original environment. For nightly's optional MuJoCo split pairing, pass `--python mjwarp.optix=/absolute/path/to/optix/python` (or quote `"mjwarp.optix"` as a `[python]` key). This does not replace the usual `mjwarp` interpreter.

Set camera `outputs=dict.fromkeys(("rgb", "depth", "seg_visual"), "mjwarp.optix")`. This uses the same lighting, depth-derived normals, label palette and device-side packing. Rendering runs eagerly; physics graphs are unchanged. Masks gather the selected rows from a full draw to preserve native world-cell coordinates. The packed cells have finite extent: keep geometry in the initial workspace. Large offsets can change hits at silhouette boundaries. Smooth cloth and volume flexes are supported, but 1-D flexes, particles and splats are not. An absent OptiX runtime or a rejected native backend raises `UnsupportedError`, never an implicit switch to `raytrace`.

## Measurements

From the package's `VALIDATION.md`, on an RTX PRO 6000 Blackwell (GPU 0), Python 3.12, PyTorch 2.14, MuJoCo / MuJoCo Warp 4.1.0, Warp 1.19.0.

**Drift from CPU MuJoCo**, both with a 2 ms physics step and a 20 ms control interval, from identical L1 state and actuator targets:

| Scene | Signal | RMS | Max abs. |
|---|---|---:|---:|
| two_link_arm (50 ticks) | Joint angle (rad) | 3.46e-08 | 1.49e-07 |
| two_link_arm (50 ticks) | Joint velocity (rad/s) | 4.7e-07 | 1.85e-06 |
| box_drop (30 ticks) | Translation (m) | 1.49e-07 | 1.78e-07 |
| box_drop (30 ticks) | Rotation (rad) | 2.47e-07 | 9.36e-07 |
| box_drop (30 ticks) | Linear velocity (m/s) | 8.29e-07 | 2.42e-06 |
| box_drop (30 ticks) | Angular velocity (rad/s) | 7.46e-06 | 2.57e-05 |

These do not establish bitwise determinism or long-horizon parity in contact-rich tasks.

**Real assets.** 17 of 17 Menagerie cases passed `Asset.load`, build and graph capture, masked reset, and finite state after 10 steps on two CUDA worlds: FR3, Panda, iiwa 14, UR5e, Go2, ANYmal C, Barkour v0, Spot, Spot Arm, Shadow Hand, Robotiq 2F-85, Allegro, Crazyflie 2, Skydio X2, Robot Soccer Kit, a manipulation box and the RealSense D435i mesh. This measures loading, reset and stepping, not task success.

**Physics throughput**, Menagerie FR3 with a box and floor, cached kernels, `dt = 0.002 s`, no observations or actions in the timed loop:

| Envs | Batch steps/s | Env-steps/s | Build s | Capture s | Process VRAM MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 3,487 | 3,487 | 4.12 | 0.96 | 750 |
| 64 | 2,943 | 188,367 | 4.07 | 1.17 | 750 |
| 1,024 | 2,597 | 2,659,370 | 4.08 | 1.12 | 1,134 |
| 4,096 | 2,130 | 8,726,210 | 4.30 | 0.99 | 2,384 |

With an empty Warp cache, a one-env build took 84 s, almost all graph capture and JIT compilation.

**Rendering**, one camera with RGB, depth and segmentation together, including BVH refit and device-side packing, no host readback:

| Envs | Resolution | Batch renders/s | Frames/s | First render s | Process VRAM MiB |
|---:|:---|---:|---:|---:|---:|
| 1 | 320×240 | 52.5 | 52 | 5.68 | 752 |
| 64 | 160×120 | 81.4 | 5,210 | 0.27 | 824 |
| 64 | 320×240 | 79.1 | 5,060 | 0.39 | 928 |
| 64 | 640×480 | 60.2 | 3,854 | 0.27 | 1,492 |
| 1,024 | 128×96 | 60.3 | 61,769 | 0.30 | 1,240 |

The workstation is shared; these are observations, not guarantees. `VALIDATION.md` lists the commands, including `packages/unienv-sim-mjwarp/tools/validate.py` for the corpus and the benchmarks.

## Conformance

```bash
CUDA_VISIBLE_DEVICES=0 pytest packages/unienv-sim-mjwarp/tests        # backend-specific tests
CUDA_VISIBLE_DEVICES=0 pytest --pyargs unienv_sim.conformance --backend mjwarp --drift-anchor mujoco \
  --report mjwarp.json
```

See the [support matrix](support-matrix.md#mjwarp) for the latest committed report.

### Deformable throughput

One 5×5 cloth per environment, 2 ms discrete steps, no gravity or obstacles, no host readback.
Five repetitions of 500 warmed steps on the RTX PRO 6000 Blackwell Max-Q:

| Envs | Batch steps/s | Env-steps/s | Step only | Step + fresh CUDA state | Host time to issue `state()` |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,761 | 1,761 | 568 µs | 574 µs | 71 µs |
| 64 | 1,298 | 83,099 | 770 µs | 784 µs | 89 µs |
| 1,024 | 625 | 640,434 | 1,599 µs | 1,603 µs | 106 µs |

The wall-clock timings synchronize CUDA at the end of each block; host dispatch can overlap
GPU stepping, so the last column is not additive. The small differences in total time are near
run-to-run noise. Reproduce with `python scripts/benchmark_deformables.py --report build/deformable-benchmark.json`.

### Deformable calibration

Against MuJoCo 4.1.0, MJWarp 4.1.0 reached these normalized RMSEs on the shared fixtures:

| Case | Starting candidate | Fitted candidate |
| --- | ---: | ---: |
| Cloth sag | 2.99% | 0.0066% |
| Cloth drape | 0.265% | 0.103% |
| Rod cantilever | 3.14% | 3.01% |
| Volume compression (CPU reference smoke) | 16.06% | 10.92% |
| Volume bounce (CPU reference smoke) | 4.65% | 3.10% |

The cloth fit used `young ≈ 19,999.63` Pa and native `damping ≈ 0.0029895`; the rod fit
used `young ≈ 18,190.46` Pa; the volume smoke fit used `young ≈ 16,680.87` Pa. These fits apply to the measured fixtures only. The starting
candidate used 18,000 Pa, not the backend's defaults. Example:

```bash
python scripts/calibrate_deformables.py mjwarp cloth_sag cloth_drape \
  --parameter young=18000,10000,30000 --parameter damping=.003,.001,.008 \
  --report build/calibration-cloth.json
```

Use `CalibrationResult.apply(material)` to install a fit explicitly. The report stores the
reference and residual and does not change authored SI values. Volume and particle fixtures do
not yet have a cross-backend fit against their designated Genesis reference.

### Deformable display normals

MJWarp 4.1.0 ray hits shade cloth and volume triangles with geometric face
normals. `create_render_context(flex_render_smooth=True)` rounds the *shape*
of the extruded cloth rim; it does not interpolate the normals used for
lighting. Rods use native analytic capsules. For smooth cloth or volume RGB,
use a split render route such as `mujoco.gl` or Blender; the Warp physics can
stay unchanged.
