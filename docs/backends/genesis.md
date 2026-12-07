# Genesis

`unienv-sim-genesis` runs rigid physics and cameras through one batched [Genesis](https://genesis-world.readthedocs.io) scene. It targets Genesis 1.4.6 on Python 3.12 or newer.

```bash
pip install -e "packages/unienv-sim-genesis[sim]"     # genesis-world >= 1.4.6, < 1.5
pip install -e "packages/unienv-sim-genesis[batch]"   # optional: the Madrona batch renderer
pip install -e "packages/unienv-sim-genesis[nyx]"     # optional: the Nyx path tracer
```

Discovery does not import Genesis. The backend returns **PyTorch tensors on its device**, so write tasks with the world's array backend (`self.backend` in a node) rather than NumPy; Getting Started's task does. Select the GPU with `CUDA_VISIBLE_DEVICES` before starting the process: Genesis's CPU / CUDA initialization and its global seed are process-wide. The first build compiles Genesis kernels and can take minutes; later builds use the cache.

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

- State is in canonical IR order; root twists and contact forces are in world coordinates. Spherical joints keep their quaternion coordinates; internal floating and planar joints map to grouped native translation and rotation DOFs.
- Drives use native PD where a DOF has one drive; when several actuators share a DOF, their separately clipped forces are summed.
- Options: `timestep` (default: a divisor of `control_dt` no larger than 2 ms), `substeps`, `rigid` (Genesis rigid-solver options other than the ones the adapter manages: timestep, gravity, batched link information), `nyx_spp` and `nyx_denoise` for Nyx cameras, `logging_level`.
- Seeding is `global`: one seed per batch, derived from the world seed.
- **Slots.** `park` slots keep a native body per choice, held at separated park poses outside the view; activation restores the variant's logical state. `reload` slots load one build-time choice for all rows. Genesis's heterogeneous bindings assign variants at build with no API to switch them on a masked reset, so `native` slots are not advertised. Masked state writes and resets work; masked structural reload does not.
- **Components.** `Contact` reports per-link net force, NaN on selected rows until a physics step. `BodyProperties` sets masked mass (scaling inertia) and friction. The `ObjectSpec` `mass` and `friction` shorthands can be sampled per environment and are reapplied on reset.
- Scalar joint couplings and point / weld loop closures are restored from the IR (not lost in the URDF export). Geometry scale is uniform and fixed at build.
- Not advertised: restitution, tendons, deformables, particles and splats. The portable `EEFPoseController` works, including its L1 replay state; there is no native IK override.

Genesis loads URDF + GLB exports, generated from the canonical IR (`asset_targets=("urdf+glb",)`), so it keeps full PBR materials on its rasterizer.

## Rendering

| Variant | Outputs | Materials | Device |
| --- | --- | --- | --- |
| `genesis.raster` (default) | RGB, metric optical-axis depth, link segmentation | GLB base color, metallic / roughness, normal, occlusion and emission maps | CUDA or CPU; offscreen OpenGL |
| `genesis.batch` | RGB, depth, segmentation | Base color and albedo | CUDA; Madrona raster mode |
| `genesis.nyx` | RGB only | Albedo, scalar roughness / metallic; HDRI lighting from `Lighting.env_map` | CUDA; Nyx plugin |

- For Nyx RGB with depth and segmentation, route those outputs to `genesis.raster` in `CameraSpec.outputs`.
- Camera transforms follow OpenCV; the rasterizer uses the pinhole projection directly. For non-centered or non-square-pixel intrinsics, batch and Nyx render a wider supersampled image and pick the nearest ray per output pixel.
- The mask selects the returned rows; the native renderer may still render the full camera batch.
- Segmentation ids are stable within a scene, with names in the output metadata.
- `rgb_debug` uses the core's depth-tested overlay (with RGB and depth outputs); Genesis has no separate native debug pass.
- As a separate renderer for another backend's physics, Genesis updates each visual link from the synced canonical link poses; it does not re-simulate. A scene with no Genesis camera requests exports no visuals.

## Measurements

From the package README: `packages/unienv-sim-genesis/examples/benchmark_fr3.py` loads the Menagerie FR3 through `Asset.load`, adds a box, checks a packed L0 / L1 state round trip and masked writes, and drives a 0.18 rad position target through `ActuatorTargetNode`. On an RTX PRO 6000 at 320×240 (Nyx at 2 samples per pixel), all nine configurations returned semantic segmentation labels and tracked the commanded joint to 0.00545 rad maximum error after 0.36 s.

| Renderer | Envs | Cached compile (s) | Reset incl. build and first frame (s) | Masked RGB (ms) | Process VRAM (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raster | 1 | 3.13 | 9.38 | 4.3 | 2258 |
| Raster | 8 | 3.06 | 8.83 | 9.6 | 2276 |
| Raster | 64 | 3.05 | 9.48 | 61.8 | 2556 |
| Batch | 1 | 4.16 | 9.91 | 3.4 | 6864 |
| Batch | 8 | 4.50 | 10.35 | 3.7 | 6943 |
| Batch | 64 | 4.21 | 10.06 | 5.4 | 7475 |
| Nyx + raster | 1 | 3.84 | 10.08 | 3.4 | 2311 |
| Nyx + raster | 8 | 3.92 | 10.04 | 9.5 | 2350 |
| Nyx + raster | 64 | 3.75 | 10.10 | 59.4 | 2644 |

VRAM is sampled per process after the rollout (physics, rendering and runtime; not peak or renderer-only). Masked RGB requests the even-numbered environments. Cold FR3 compiles took two to three minutes. Madrona's ray-tracing mode was not used: the installed wheel has no BVH kernel for this GPU, while its raster mode works.

```bash
CUDA_VISIBLE_DEVICES=0 python packages/unienv-sim-genesis/examples/benchmark_fr3.py --renderer nyx --envs 8
```

## Conformance

```bash
CUDA_VISIBLE_DEVICES=0 pytest packages/unienv-sim-genesis/tests        # backend-specific regressions
CUDA_VISIBLE_DEVICES=0 pytest --pyargs unienv_sim.conformance --backend genesis --report genesis.json
```

`UNIENV_GENESIS_TEST_DEVICE=cpu` runs the backend-specific suite on CPU. See the [support matrix](support-matrix.md#genesis) for the latest report.

## Extending to multiphysics

Soft bodies and particles would be separate bindings next to the rigid one, built from the canonical rest geometry, with masked vertex or particle state reads, writes and render synchronization. Each representation is to be advertised only after it passes an independent state round trip and reset probe.
