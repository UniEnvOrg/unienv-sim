# UniEnv Sim: MuJoCo Warp

Install `unienv-sim-mjwarp[sim]` on the CUDA simulation host. Installing without the
extra is sufficient for plugin discovery. The tested stack is MuJoCo 4.1.0,
MuJoCo Warp 4.1.0, warp-lang 1.19.0 and CUDA-capable PyTorch. No OpenGL context
is used for rendering.

```python
from unienv_sim import make_world

world = make_world(scene, physics="mjwarp", num_envs=1024, device="cuda:0", seed=42)
world.reload()
world.reload_stage2()
world.after_reload()
world.step()
state = world.state()  # a cached snapshot of torch.Tensor leaves on cuda:0
world.close()
```

- **Physics:** one native model and `nworld = num_envs`. `step` (including all
  substeps, body poses and net contact force) and the native reset run as CUDA
  graphs. Mask arguments accept (N,) boolean arrays and pack selected rows in
  environment order. Native `tensor(name)` provides zero-copy Torch views for
  extensions; those views are live and are not snapshots. Use `write_state`
  to set canonical state and refresh derived poses. A world should be used on
  one ordered CUDA stream at a time; synchronize explicitly before handing it
  to an unrelated stream.
- **Batch randomization and replay:** deterministic per-environment scene draws
  are owned by UniEnv Sim. MJWarp exposes no simulator RNG seeding here. The
  optional `PhysicsSpec.backends["mjwarp"]["adapter"]["deterministic"] = True`
  requests upstream `mujoco_warp.DeterminismType.ALL` (contact sorting,
  constraint ordering, and deterministic atomic reductions) before graph
  capture. The active physics plan then advertises `per_process`, not
  cross-device bitwise replay. The default is unchanged (`False`).
- **Body properties:** the `BodyProperties` component changes mass (with scaled
  inertia and recomputed derived constants), sliding friction and restitution
  per environment. Portable restitution maps to direct `solref` at the physics
  substep with stiff `solimp`; the actual bounce also depends on the contact and
  solve. Per-body friction/restitution requires contact geoms with a uniform
  scalar value and no overriding explicit contact pairs.
- **Slots:** `park` (default), `native` and batch-wide `reload`. Native switches
  free, single-link mesh or primitive objects on one body per slot. Use `park`
  for articulated choices, explicit contact pairs or the CPU sidecar. Masked
  reload redraws selected rows within the compiled topology. Parked variants
  are frozen, hidden from rays, and spaced apart. Row-local `geom_margin` and
  `pair_margin` suppress ordinary and explicit-pair constraints respectively;
  infinite planes cannot themselves be parked.
- **Rendering:** fused by default, also usable as a split renderer. `mjwarp.raytrace`
  returns HWC `uint8` RGB, optical-axis `float32` depth in metres (camera `far`
  on a miss), camera-facing depth-derived normals, and `int32` entity/link/visual
  labels (zero for background). Masked rigid and flex ray batches compact rows.
  Rod, cloth and volume surfaces follow canonical vertices in fused and split
  rendering. `VisualMaterials` supports row-local base RGBA on ordinary geoms. Pinhole cameras may be mounted on asset
  links/sites. Native Phong shading uses base color plus one texture, not PBR;
  texture opacity is not used. Native procedural textures require a verbatim
  source such as `Asset.load({"mujoco": path}, canonical="mujoco")`: the current
  asset IR cannot round-trip them. Use the core overlay for debug drawings.
- **Texture precision:** MJWarp stores 8-bit textures. The renderer decodes
  sRGB base-color maps to 8-bit linear RGB on a render-only model copy,
  leaving alpha, data maps and the physics model untouched. Dark gradients
  can show banding: under unit diffuse lighting, 0–64 sRGB maps to 14 levels
  (0, 13, 22, 28, 34, 38, 42, 46, 50, 53, 56, 59, 61, 64). The largest
  absolute error on that ramp is 6 codes, versus 73 without decoding.
- **Lighting:** Distant, point and spot lights (hard shadows) and a uniform
  ambient dome can vary per environment. A color or texture `Background` uses
  MJWarp's shared skybox and never illuminates the scene. Textured domes and
  area emitters use reported `Lighting` fallbacks; use ranked `Alternatives`
  to pick a separate native lighting rig for this renderer.
  Runtime camera poses and direct lights can vary per environment. Dome edits
  can vary per environment only if they do not also change the shared skybox.
- **Splats:** `SplatSpec` accepts standard 3DGS PLY (positions, log-scales, wxyz
  rotations, opacity logits and DC color; not USD or higher-order SH). Native
  RGB compositing and occlusion use the full batch; only requested rows are
  returned. Native splat depth is reported at the opacity cutoff, otherwise
  the depth behind the splats. A segmentation request in a splat scene raises
  a composition error: native IDs cannot label visible splats. Authored
  higher-order SH produces an `approximated` disposition in RGB metadata. Splat
  transforms and skyboxes are
  established at full reload, not changed per tick.
- **Box contacts:** MJWarp defaults to `option.disableflags=["nativeccd"]`.
  This selects the dedicated box–box collision routine, as in CPU MuJoCo.
  MJWarp 4.1.0's generic convex routine can place a thin box on the wrong
  face of a much larger one and reverse the contact normal. An explicit
  `PhysicsSpec.backends["mjwarp"]["option"]["disableflags"]` list replaces
  the default **in full**: include `"nativeccd"` alongside your other flags
  to keep this fix. Use `[]` to restore the upstream default. CPU MuJoCo
  options are unchanged. Do **not** copy this flag onto a CPU MuJoCo model
  meant to match MJWarp: on MJWarp 4.1 it only reroutes box–box, while on CPU
  (where box–box always uses the primitive) it moves every mesh and convex
  contact from native CCD to libccd. CPU with `nativeccd` enabled, its
  default, gives the same mesh contacts as MJWarp with or without the flag.
- **Physics options:** `timestep`, `substeps`, `iterations`, `integrator`, `cone`,
  `impratio`, `deterministic` and MJWarp buffer capacities `nconmax`, `nccdmax`, `njmax`,
  `njmax_nnz`, under `PhysicsSpec.backends["mjwarp"]["adapter"]`. Specifying any
  capacity disables automatic rigid-scene sizing. `overflow` defaults to `"native"`:
  MJWarp keeps its device prints and native exceptions, and the adapter reads no
  flags at reset, reload or close. At those boundaries, opt into `"raise"` for
  an exception or `"warn"` for one Python warning per build. `debug_checks=True`
  checks on `state()` even in native mode. `"ignore"` silences Python and device
  overflow notifications. Rod, cloth and volume
  are supported; only cloth self-collision is claimed. Particles and native IK
  are not declared. Some native
  actuators (e.g. site/thruster transmissions) can exist and run in the native
  model without a canonical scalar-joint target in the asset IR.

`native_state(mask=...)` captures integration fields, row-local parameters and
last-solve inputs for declared sensors. Restore with
`write_native_state(packet, mask=...)`. Use the same scene and backend; there is
no model-identity check. GPU contact assembly does not promise bitwise
re-execution. Arbitrary native model edits, sleeping, RNG, render state and host
episode state are not covered.

See [Validation](VALIDATION.md) for conformance, drift, the real-asset corpus,
performance and commands to reproduce the results.

## Segmentation lookup cost

Median microseconds for **one** visual-to-link gather on an RTX PRO 6000 Blackwell Max-Q (CUDA event time). Each case
uses the renderer's warmed `int32` frame, 10 warm-ups and 60 samples in a
separate benchmark process. The measurement excludes native rendering, ID
packing/readback, transfers and lookup-table creation; it is not frame latency.

| Renderer | 1 env, 320×240 | 1 env, 640×480 | 64 envs, 320×240 | 64 envs, 640×480 |
| --- | ---: | ---: | ---: | ---: |
| `mjwarp.raytrace` | 52.4 | 37.6 | 37.4 | 94.4 |

Segmentation is available for rigid visuals, not Gaussian splats: the native
segmentation buffer identifies rigid geom hits only.

To reproduce from the repository root (in the simulator environment):

```bash
CUDA_VISIBLE_DEVICES=0 MUJOCO_GL=egl python scripts/benchmark_segmentation.py mjwarp.raytrace
```

Ray tracing reuses transforms across unchanged fused frames, and keeps a bounded
cache of ray contexts by power-of-two mask capacity and output signature. No
output buffer is reused across calls while callers may still hold the returned
image. Accessing the mutable native handles bypasses the transform reuse when
untracked native edits could invalidate it. CUDA allocator reservations (Warp's
device pool and Torch's caching allocator) can remain visible in `nvidia-smi`
after a world closes; do not interpret that alone as live simulation storage.
