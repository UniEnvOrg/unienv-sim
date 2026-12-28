# Installation

[Getting started](getting-started.md#install) has the short version. This page lists the optional extras and shows how to check an installation. Each [backend page](backends/index.md) covers its simulator's own requirements.

## Core extras

The core package, `unienv-sim`, has these optional extras:

| Extra | Installs | Needed for |
| --- | --- | --- |
| `mjcf` | `mujoco` | Importing and exporting MJCF (`Asset.load("robot.xml")`) |
| `mesh` | `trimesh`, `pygltflib`, `pycollada`, `scipy`, `pillow` | Mesh visuals, glTF / GLB, inertia from meshes |
| `usd` | `usd-core` | USD import and export |
| `viz` | `viser`, `trimesh` | The browser viewer |
| `overlay` | `warp-lang` | The debug overlay on CUDA (CPU uses NumPy) |
| `ik` | `mink`, `mujoco`, `pyroki` (pinned Git revision) | Portable end-effector IK. Included by the simulator backend packages; install explicitly for a core-only reference world. |
| `conformance` | `pytest`, `mujoco` | The conformance kit |

For example, to import MJCF and mesh files:

```bash
pip install -e "packages/unienv-sim[mjcf,mesh]"
```

## Backend packages

A backend package's `sim` extra installs the simulator itself. Without it, the package still registers its declarations, so `python -m unienv_sim backends` can list it on machines that don't host it.

## Check what is installed

```bash
python -m unienv_sim backends
```

```text
genesis (unienv-sim-genesis 0.0.1): enabled
  physics: PhysicsCapabilities(parallel_envs='batched', devices=('cuda', 'cpu'), seeding='global', ...)
  components: Deformables, Particles, Contact, BodyProperties
  render: RenderCapabilities(renderers=('raster', 'batch', 'nyx'), ...)
  contracts: {'World': '>=1,<2', 'Renderer': '>=1,<2', 'Contact': '>=1,<2', ...}
mujoco (unienv-sim-mujoco 0.0.1): enabled
  physics: PhysicsCapabilities(parallel_envs='batched', devices=('cpu',), seeding='none', ...)
  components: Contact, SurfaceVelocity, Suction, BodyProperties, Deformables
  render: RenderCapabilities(renderers=('gl', 'filament'), ...)
  contracts: {'World': '>=1,<2', 'Renderer': '>=1,<2', 'Contact': '>=1,<2', ...}
reference (unienv-sim 0.0.1): enabled [testing backend, not a simulator]
  ...
reference-camera (unienv-sim 0.0.1): enabled [testing backend, not a simulator]
  ...
```

(Example with Genesis and MuJoCo installed; lines shortened.)
