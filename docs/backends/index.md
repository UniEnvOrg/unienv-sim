# Backends

Each backend is a plugin package. Pick one below, then check the features you need in the [support matrix](support-matrix.md), which is generated from each backend's declarations and conformance reports. The backend pages add what the matrix can't say: options, limits and measurements.

## Choosing a backend

| You want | Use |
| --- | --- |
| To test task, node or plugin code without a simulator | `reference` |
| CPU physics with contacts, tendons and loop closures; the parity anchor for drift checks | `mujoco` |
| Thousands of MuJoCo environments on one GPU, with drift from CPU MuJoCo near float precision | `mjwarp` |
| Jitted JAX rollouts with device-resident physics state | `mjx` |
| GPU-batched rigid physics, PBR rasterization or path-traced RGB | `genesis` |
| Gaussian splats in camera images | `genesis.nyx` and `isaaclab-newton.warp` (RGB), `mjwarp` (RGB and depth) |
| A different renderer for the same physics | Any physics backend with `render="<backend>"`, or per output in `CameraSpec.outputs` |

## Available backends

| Backend | Package | Roles | Status on `main` |
| --- | --- | --- | --- |
| [MuJoCo](mujoco.md) | `unienv-sim-mujoco` | physics + render (`gl`, `filament`) | Available. |
| [Genesis](genesis.md) | `unienv-sim-genesis` | physics + render (`raster`, `batch`, `nyx`) | Available. Rigid physics with fixed tendons and native IK; cloth, volumes, rods and particles. |
| [MuJoCo Warp](mujoco-warp.md) | `unienv-sim-mjwarp` | physics + render (`raytrace`) | Available. Batched CUDA physics. |
| [MJX](mjx.md) | `unienv-sim-mjx` | physics | Available. Pure JAX physics or the UniEnv stateful adapter. |
| [Isaac Lab](isaac-lab.md) | `unienv-sim-isaaclab` | physics + render (`ovrtx`, `warp`, `optix`) | Newton or OvPhysX with OVRTX. Warp and OptiX on Newton. |
| [Blender](blender.md) | `unienv-sim-blender` | render | Cycles and EEVEE; split or hosted render-only. |

The core package also ships the [reference backend](reference.md) (`reference`, plus the render-only `reference-camera`): a kinematic test double with no contacts, gravity or dynamics. It backs the core's tests, the conformance kit's self-checks and the [plugin guide](../guides/writing-a-backend.md). It is not a simulator, so it is left out of this table, the support matrix and drift comparisons.

Each package registers a `BackendSpec`; see [Plugins](../concepts/plugins.md).
