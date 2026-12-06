# UniEnv Sim — MuJoCo CPU

Install `unienv-sim-mujoco[sim]` to run the plugin. The spec is discoverable
without importing or installing MuJoCo. Physics runs on the CPU with one shared
`MjModel` and one `MjData` per environment. Classic GL (`mujoco.gl`) is the
default renderer; for headless work set `MUJOCO_GL=egl` **before importing
MuJoCo**. Select `mujoco.filament` for headless Vulkan. That variant needs the
MuJoCo wheel's `mjrf` bindings and a working Vulkan driver. The adapters return
RGB uint8, optical-axis depth in metres, and integer segmentation with stable
entity/link labels. Shader/material appearance differs; the geometric camera
contract is the same. Debug geoms render in a separate pass. Mesh debug drawing
is wireframe; text labels require classic GL.

```python
from unienv_sim import Asset, RobotSpec, SceneSpec, make_world

scene = SceneSpec(.02, robots=[RobotSpec("arm", Asset.load("arm.xml"))])
world = make_world(scene, physics="mujoco", num_envs=16)
world.reload(seed=14)
world.reload_stage2()
world.after_reload()
world.step()
model, data = world.native                 # data is a tuple in env order
world.close()
```

- Physics options: `timestep`, `substeps`, `iterations`, `integrator` (default
  `implicitfast`), `cone`, `impratio`, `threads` (default 1). The native step
  times substeps must divide the control period. Serial stepping is faster for
  the verified small scenes; worker threads are opt-in for heavier models.
- The backend has no simulator RNG to seed for supported features. Clean-reset
  replay is bitwise on the same binary, CPU and settings; this does not imply
  bitwise L0/L1 checkpoint replay. The native handle is not safe to mutate while
  the backend is stepping or rendering.
- Park slots freeze, hide and separate inactive variants, with scoped geom
  collision masks during their serial simulation. This is **not** an independent
  per-env model toggle. Explicit contact pairs bypass MuJoCo's geom masks and
  are rejected on parked variants. Reload slots compile only the selected asset;
  native heterogeneous slots and masked model reloads are not supported.
- `BodyProperties` can change shared mass (inertia scales with it), sliding
  friction and approximate restitution via positive damping-ratio `solref`.
  Per-env edits, restitution ≥1, direct-format `solref` and friction/restitution
  on explicitly paired contacts are unsupported. A fixed root cannot take
  nonzero twist. Non-unit scale, flex/particles, normals and scene env maps are
  not declared. Actuation accepts stateless scalar joint drives; native-only
  transmissions, sensors, asset keyframes and special solver settings are not
  portable state. For supplied MJCF with multiple joints on one body, virtual IR
  intermediate links have FK poses but no native body ID (`-1`).

## Verification on MuJoCo 4.0.1

A corpus smoke built two environments and ran ten physics steps per asset:
16/16 Menagerie models loaded with their supplied MJCF and 15/16 with generated
MJCF (FR3, Panda, UR5e, Gen3, SO-ARM100, Allegro, Shadow, LEAP, Robotiq variants,
Google Robot, Stretch, TidyBot, Go2, G1, Talos). Go2, G1 and Talos used dynamic
roots. Stretch's generated export is rejected by MuJoCo with a too-small mesh
volume; use the supplied MJCF (`Asset.load({"*": path})`) for that model. A
uniformly spaced, sorted sample of 240 of the 1,030 MuJoCo Scanned Objects MJCF
models passed with supplied files, as did two 16-object scenes using different
assets in one model. Projection, depth, segmentation and debug-pass tests also
passed with Filament forced to Mesa llvmpipe software Vulkan. These are
load/step and render contract checks, not exhaustive
asset parity or controller-stability claims.

Local serial benchmark, batch calls/s (aggregate env-steps/s), with kinematics
and contact snapshotting enabled, control timestep 20 ms / physics step 2 ms:

| Scene | 1 env | 16 envs | 256 envs |
|---|---:|---:|---:|
| Two-link arm | 13,643 (13,643) | 1,186 (18,974) | 42.7 (10,930) |
| Menagerie FR3 | 15,940 (15,940) | 823 (13,161) | 55.0 (14,087) |

Four threads reproduced the sampled serial trajectories bit-for-bit, but were
slower at 16/256 envs (arm: 307/17 calls/s; FR3: 326/19 calls/s). One warm
320×240 camera producing RGB, depth and seg took 71.6 ms on classic GL and
11.3 ms on Filament/Vulkan on the test host. Timings are measurements, not
performance guarantees.
