# Backends

Each backend is a plugin package that registers a `BackendSpec` (see [Plugins](../concepts/plugins.md)). The [support matrix](support-matrix.md) is generated from those specs and the committed conformance reports; this section adds a page per backend with what the matrix can't say: options, limits and measurements.

| Backend | Package | Roles | Status on `main` |
| --- | --- | --- | --- |
| [Reference](reference.md) | `unienv-sim` | physics + render; render-only `reference-camera` | Available. A kinematic contract test double, not a simulator. |
| [MuJoCo](mujoco.md) | `unienv-sim-mujoco` | physics + render (`gl`, `filament`) | Available. |
| [Genesis](genesis.md) | `unienv-sim-genesis` | physics + render (`raster`, `batch`, `nyx`) | Available. Rigid physics. |
| [MuJoCo Warp](mujoco-warp.md) | `unienv-sim-mjwarp` | physics + render | In progress, on its own branch. |
| [MJX](mjx.md) | `unienv-sim-mjx` | physics | In progress, not started on `main`. |
| [Isaac Lab](isaac-lab.md) | `unienv-sim-isaaclab` | physics + render | In progress, not started on `main`. |
| [Blender](blender.md) | `unienv-sim-blender` | render | In progress, not started on `main`. |

Backends marked in progress register nothing on `main`: `make_world(..., physics="mjwarp")` fails with the list of installed backends. Their pages describe what is planned, from the [design document](../design/index.md#backends).

## Choosing a backend

| You want | Use |
| --- | --- |
| To test task, node or plugin code without a simulator | `reference` |
| CPU physics with contacts, tendons and loop closures; the parity anchor for drift checks | `mujoco` |
| GPU-batched rigid physics, PBR rasterization or path-traced RGB | `genesis` |
| A different renderer for the same physics | Any physics backend with `render="<backend>"`, or per output in `CameraSpec.outputs` |
