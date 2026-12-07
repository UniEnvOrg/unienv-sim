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
| `genesis.nyx` | RGB, including Gaussian splats | Albedo and scalar roughness/metallic; HDRI lighting | CUDA; Nyx plugin |

Camera transforms follow OpenCV. The rasterizer uses the specified pinhole
projection directly. For a non-centered or non-square-pixel calibration, Batch
and Nyx render a wider, supersampled centered image and pick the nearest source
ray for each output pixel. The mask selects returned rows; the native renderer
can still render a full camera batch. For Nyx RGB with depth and segmentation,
route those two passes to `genesis.raster`. Segmentation IDs are stable within
a scene and published as names in the output metadata. For `rgb_debug`, use
the core depth-tested overlay with RGB and depth outputs; Genesis does not
provide a separate native debug pass.

**Lighting.** Raster has four distant or point lights, a uniform ambient
term and a color background. Madrona batch supports distant, point and spot
lights with native shadow controls, but not an adjustable ambient dome or
background. Nyx accepts physical distant (lux) and local (candela derived from
lumens) lights, and uniform or textured domes. It cannot separate the visible
sky from IBL, or set authored area emitter dimensions through the current SDK.
Lighting is shared across Genesis environments. Use ranked `Alternatives` for
different looks and inspect `world.render_pipeline.lighting_report()` for the
chosen option and any approximations.

Camera poses are mutable per environment. Runtime lighting edits are broadcast
only; Madrona rebuilds its render buffers, and Nyx reloads its render scene,
without rebuilding or stepping physics.

**Gaussian splats.** Add `SplatSpec("cloud", "scene.ply", pose=Pose(...))` to
`SceneSpec.splats` and route RGB to `genesis.nyx`. Nyx reads standard 3DGS PLY
(ASCII or binary little-endian) and SPZ (v2 verified); raw `.splat` and USD
ParticleFields are not accepted here. Asset coordinates are local Z-up, with
`pose` in metres and quaternion wxyz. The asset's anisotropic Gaussian scales,
rotations, opacity and spherical-harmonic colors are interpreted by Nyx; no
extra scale, tint or opacity override is exposed in `SplatSpec`. Convert assets
whose units or axes differ before loading. The pose is fixed at build and shared
by all envs and Nyx cameras; differing per-env draws are rejected. To move the
whole cloud, change its authored pose and rebuild the scene. Splats have no
physics state or collisions.

You may separately route depth and segmentation to `genesis.raster` (or
`genesis.batch`), but these return only rigid geometry. Output metadata has
`includes_splats=True` for Nyx RGB and `False` for those geometry passes. The
core rejects a depth-tested debug overlay with splat-free depth; it cannot
occlude correctly against the cloud.

**Rigid physics.** State is in canonical IR order; base twists and contact forces
are in world coordinates. Spherical joints keep their quaternion coordinates.
Internal floating and planar joints are resolved as grouped native translation
and rotation DOFs. Drives use native PD where a DOF has one drive; when several
actuators share a DOF, their separately clipped forces are summed. `timestep`
sets the Genesis scene step (default: a divisor of `control_dt` no larger than
2 ms); `substeps` subdivides it. `options={"rigid": {...}}` passes solver options
other than the adapter-controlled timestep, gravity and batched link information.
`render_options={"genesis": {"nyx_spp": 4, "nyx_denoise": True}}` configures Nyx cameras.

`park` slots keep a native body for every choice. Inactive bodies are held at
separated park poses outside the view, and activation restores the variant's
logical state. The adapter enforces a 10 km safety envelope and rejects park choices with
infinite colliders or scenes with deformables; use `reload`, which loads a
single build-time choice for all rows.
Genesis 1.4.6 computes a balanced env-to-variant assignment at build. Collider,
kinematics and raster visibility tables all depend on it; Madrona visibility
only controls drawing. There is no public remap on a masked reset, so `native`
slots are not advertised.
Masked state writes and resets are supported; masked structural reload is not.

`Contact` reports per-link net force and optional packed body-local points and
normals. `BodyProperties` sets masked mass (scaling inertia) and friction.
Static object or geom restitution (`0 ≤ e < 1`) is approximated through native
solver damping; distributions and runtime restitution writes are refused.
`coup_restitution` is unrelated: it controls the legacy rigid/non-rigid coupler.
Named collision sources support distinct authored or per-environment friction.
A textured floor still uses an analytic infinite collider.

Raster and batch return `+inf` for rendered depth misses and `NaN` for
unrendered rows in sparse observations. Their camera-space normals are
reconstructed from depth, with an approximation at silhouettes. A derived
force/torque sensor balances a rigid subtree's measured acceleration and
contact forces; it is not a native constraint wrench.

PBD cloth, tetrahedral FEM volumes and fixed-capacity SPH/PBD/MPM particles use canonical state. See [deformables, coupling and renderer limits](DEFORMABLES.md).

Point/weld loops, scalar joint equalities and simple fixed tendons are restored
from IR. A force-free unbounded tendon measures length without adding a
constraint. A fixed length on one or two scalar joints becomes a joint equality.
For an MJCF position/velocity drive on a one-coordinate tendon (including two
joints related by an explicit scalar affine coupling), the importer projects
the transmission onto that coordinate. The projection preserves work along
the equality but not how the actuator force is distributed away from it. This
supports the Menagerie Panda hand and Robotiq 2F-85 drives. Springs, damping,
length intervals and spatial, nonlinear or irreducible tendon transmissions
are rejected with a diagnostic. Commands are physical targets, not raw MJCF
controls (e.g. command Panda finger position in metres, not 0–255).

`EEFPoseController` defaults to the batched Genesis IK override and retains
its portable action, limits and L1 state. Use `solver="portable"` for PyRoki
(or NumPy if unavailable). Native IK solves an open tree and does not enforce
loop or tendon constraints on the controlled path. Named TCP offsets and
selected arm DOFs are respected.

Geometry scaling is uniform and fixed at build. Use `Asset.load(...,
overrides=...)` for authored asset overrides. Object mass/friction values can
be sampled per environment and reapplied on reset.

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

### Batched raster and gripper checks

The full-PBR OpenGL renderer uses a draw/readback loop for separate environments
in Genesis 1.4.6. Its grid mode renders a single shared viewpoint of the whole
scene and is not a drop-in replacement for independent cameras. For throughput,
explicitly route all three passes to `genesis.batch`; no silent downgrade of
`genesis.raster` materials occurs. Madrona requires equal native render sizes
within the scene and renders the full native batch before applying masks.

| Masked pass median (ms), RTX PRO 6000 / 320×240 | 1 env | 8 envs | 64 envs |
| --- | ---: | ---: | ---: |
| OpenGL RGB | 6.56 | 11.17 | 56.35 |
| Madrona RGB | 2.46 | 2.85 | 4.68 |
| OpenGL RGB + depth + segmentation | 10.49 | 29.45 | 219.95 |
| Madrona RGB + depth + segmentation | 2.97 | 4.46 | 5.27 |

`examples/benchmark_grippers.py` compares the same portable asset and physical
command ramp on Genesis and MuJoCo, without contacts from an external object.
Panda's finger mismatch stayed below 11.6 µm; trajectory drift between the two
backends was 16.0 µm RMS / 34.8 µm max. Robotiq's driver joint mismatch stayed
below 0.325 mrad; cross-backend drift was 2.43 mrad RMS / 9.17 mrad max.

### Million-Gaussian Nyx benchmark

`examples/benchmark_splats.py` generates a deterministic binary 3DGS PLY with
1,000,000 Gaussians and renders one 320×240 camera at 2 samples/pixel, denoising
off. Timings cover all environments, including GPU synchronization (15 samples
after three warm-up frames); VRAM is per-process device memory after rendering,
not peak. Empty and cloud runs are separate processes on an RTX PRO 6000.

| Envs | Cloud frame median / p95 (ms) | Empty median (ms) | Process VRAM empty → cloud (MiB) |
| ---: | ---: | ---: | ---: |
| 1 | 3.63 / 4.59 | 5.76 | 1702 → 1886 |
| 8 | 16.83 / 17.20 | 5.29 | 1723 → 1907 |
| 64 | 96.41 / 103.01 | 22.81 | 1781 → 1965 |

The cloud added 184 MiB in each run; frame time grows with the number of views,
not by replicating the asset in every environment. Load was 24.01, 16.92 and
16.01 s for 1, 8 and 64 environments respectively (includes the scene build,
not file generation; timings are sensitive to cache state).

## Segmentation lookup cost

Median microseconds for **one** visual-to-link gather on an RTX PRO 6000 Blackwell Max-Q (CUDA event time). Each case
uses the renderer's warmed `int32` frame, 10 warm-ups and 60 samples in a
separate benchmark process. The measurement excludes native rendering, ID
packing/readback, transfers and lookup-table creation; it is not frame latency.

| Renderer | 1 env, 320×240 | 1 env, 640×480 | 64 envs, 320×240 | 64 envs, 640×480 |
| --- | ---: | ---: | ---: | ---: |
| `genesis.batch` | 38.0 | 40.3 | 41.6 | 96.6 |
| `genesis.raster` | 41.1 | 39.7 | 35.7 | 87.7 |

Nyx supplies no segmentation. Madrona uses Genesis's native palette when its
cameras select one level; a mixed-level batch shares one render and maps the
native geom hits directly to each camera's requested IDs.

To reproduce from the repository root (in the simulator environment):

```bash
CUDA_VISIBLE_DEVICES=0 MUJOCO_GL=egl python scripts/benchmark_segmentation.py genesis.batch
```
