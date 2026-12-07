# UniEnv Sim: Genesis

The `genesis` entry point provides rigid physics and cameras through one batched
Genesis scene. Discovery does not import Genesis. Install the `sim` extra on
Python 3.12+ in the process running the simulator; `batch` and `nyx` install the
respective optional renderer dependencies. The adapter targets Genesis 1.4.6.

```python
from unienv_sim import make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode

world = make_world(scene, physics="genesis", device="cuda", num_envs=8, seed=7)
env = make_env(world, [ActuatorTargetNode(world, "action", "arm"),
                       JointStateNode(world, "joints", "arm"),
                       CameraNode(world, "image", "front")])
context, observation, info = env.reset()
```

The default pipeline fuses physics and render. A scene with no Genesis camera
requests does not export visuals. When used as a separate renderer, Genesis
updates each visual link from canonical link poses; it does not resimulate the
other backend. The backend returns Torch tensors on its device. Use
`CUDA_VISIBLE_DEVICES` to select the physical GPU before starting the process;
Genesis's CPU/CUDA initialization and global seed are process-wide.

| Renderer | Outputs | Material support | Device |
| --- | --- | --- | --- |
| `genesis.raster` (default) | RGB, metric optical-axis depth, link segmentation | GLB base color, metallic/roughness, normals, occlusion and emission | CPU physics or CUDA physics; offscreen OpenGL |
| `genesis.batch` | RGB, metric optical-axis depth, link segmentation | Base color and albedo | CUDA; Madrona raster mode |
| `genesis.nyx` | RGB | Albedo and scalar roughness/metallic; HDRI lighting | CUDA; Nyx plugin |

Camera transforms follow OpenCV. The rasterizer uses the specified pinhole
projection directly. For a non-centered or non-square-pixel calibration, Batch
and Nyx render a wider, supersampled centered image and pick the nearest source
ray for each output pixel. The mask selects returned rows; the native renderer
can still render a full camera batch. For Nyx RGB with depth and segmentation,
route those two passes to `genesis.raster`. Segmentation IDs are stable within
a scene and published as names in the output metadata. For `rgb_debug`, use
the core depth-tested overlay with RGB and depth outputs; Genesis does not
provide a separate native debug pass.

**Rigid physics.** State is in canonical IR order; base twists and contact forces
are in world coordinates. Spherical joints keep their quaternion coordinates.
Internal floating and planar joints are resolved as grouped native translation
and rotation DOFs. Drives use native PD where a DOF has one drive; when several
actuators share a DOF, their separately clipped forces are summed. `timestep`
sets the Genesis scene step (default: a divisor of `control_dt` no larger than
2 ms); `substeps` subdivides it. `options={"rigid": {...}}` passes solver options
other than the adapter-controlled timestep, gravity and batched link information.
`nyx_spp` and `nyx_denoise` configure Nyx cameras.

`park` slots keep a native body for every choice. Inactive bodies are held at
separated park poses outside the view, and activation restores the variant's
logical state. `reload` slots load a single build-time choice for all rows.
Genesis's heterogeneous bindings assign variants at build and do not provide
an API to switch them on a masked reset, so `native` slots are not advertised.
Masked state writes and resets are supported; masked structural reload is not.

`Contact` reports per-link net force, NaN on selected rows until a physics step.
`BodyProperties` sets masked mass (scaling inertia) and friction. Restitution,
particles, deformables, tendons and splats are not advertised. The portable
`EEFPoseController` works through the actuator contract, including its L1 replay
state; there is no native IK override. Scalar joint couplings and point/weld
loop constraints are restored from IR, not lost in the URDF export. Geometry
scaling is uniform and fixed at build. Use `Asset.load(..., overrides=...)` for
authored asset overrides. Object mass/friction values can be sampled per
environment and reapplied on reset.

A multiphysics extension would keep soft-body and particle bindings separate
from `_rigid.Rigid`, build them from canonical rest geometry, and implement
masked vertex or particle state reads, writes, and render synchronization.
Each representation should be advertised only after it passes an independent
state round-trip and reset probe; rigid link poses cannot substitute for it.

Run the backend-specific regressions and shared conformance kit from the repo:

```bash
CUDA_VISIBLE_DEVICES=0 pytest packages/unienv-sim-genesis/tests
CUDA_VISIBLE_DEVICES=0 pytest --pyargs unienv_sim.conformance \
  --backend genesis --reference-backend mujoco --report genesis-conformance.json
```

The first Genesis kernel build can take minutes. The backend-specific tests
reuse one built scene. Set `UNIENV_GENESIS_TEST_DEVICE=cpu` to run that suite on
CPU instead of CUDA.

### FR3 smoke benchmark

`examples/benchmark_fr3.py` loads Menagerie FR3 through `Asset.load`, adds a box,
checks a packed L0/L1 state round trip and masked writes, and drives a 0.18 rad
position target through `ActuatorTargetNode`. Use `--png-dir` to save the images.
On an RTX PRO 6000, at 320×240 and Nyx at 2 spp, all nine configurations returned
semantic segmentation labels and tracked the commanded joint to 0.00545 rad
maximum error after 0.36 s. Nyx depth and segmentation used the raster pass.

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

VRAM is sampled per process after rollout (physics, rendering and runtime
included; not peak or renderer-only memory). Masked RGB requests even-numbered
environments; native rendering can still include the full batch. Cold FR3
compiles took about two to three minutes on this machine. Madrona's ray-tracing
mode was not used: the installed wheel has no executable BVH kernel for this
GPU, whereas its raster mode works.
