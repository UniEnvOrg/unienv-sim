---
title: UniEnv Sim
hide:
  - navigation
  - toc
---

# UniEnv Sim

Describe a robot scene once, then run it on several simulators and renderers with the same observations and actions. You pick the simulator when you build the environment.
{ .us-lede }

<div class="us-actions" markdown>
[Get started](getting-started.md){ .us-primary }
[Choose a backend](backends/index.md#choosing-a-backend)
[Browse the asset library](asset-library/index.md)
</div>

<figure class="us-renders" markdown>
<div markdown>
<div markdown>
![A Unitree R1-A7-D robot with two Dex3 hands, ray traced by OVRTX](img/home/r1-ovrtx.webp){ width=640 height=480 }
**OVRTX**, ray traced
</div>
<div markdown>
![The same robot and pose, rasterized by MuJoCo Filament](img/home/r1-filament.webp){ width=640 height=480 }
**MuJoCo Filament**, PBR raster
</div>
<div markdown>
![The same robot and pose, rasterized by MuJoCo GL](img/home/r1-gl.webp){ width=640 height=480 }
**MuJoCo GL**, raster without PBR
</div>
</div>
<figcaption markdown>One published robot, `robots/assembled/unitree_r1_a7_d__dex3@0.5.0`, drawn by three renderers. [Browse all robots](asset-library/robots/index.md).</figcaption>
</figure>

## What it does

<div class="us-split" markdown>
<div markdown>

UniEnv Sim is built on [UniEnv](https://unienvorg.github.io/UniEnv/)'s World / WorldNode system, so a simulated environment is an ordinary UniEnv environment with typed, batched spaces. The same task code can span:

- several simulators, chosen when the world is built rather than in the task
- a physics backend paired with a separate renderer, or one backend doing both
- simulation and real robots, which share the per-environment schema of observations and actions
- state recorded on one backend and replayed or re-rendered on another

</div>
<div markdown>

```python title="From examples/first_scene_mujoco.py"
--8<-- "examples/first_scene_mujoco.py:49:58"
```

[The full example](getting-started.md#the-same-pattern-on-mujoco) loads a Franka FR3, a floor and a falling cube. To run it on another backend, change the backend name and device.

</div>
</div>

## Find your way { #start-here }

<div class="us-links">
<a href="getting-started/"><strong>I'm new here</strong>Install the packages and build a first scene, with or without a simulator.</a>
<a href="backends/"><strong>I'm choosing a backend</strong>Compare roles, renderers, limits and measured support.</a>
<a href="asset-library/"><strong>I need an asset</strong>Search robots, objects, fixtures, scenes, HDRIs and textures, and copy a pinned load snippet.</a>
<a href="contributing/"><strong>I want to contribute</strong>Add a backend, publish assets, or improve these docs.</a>
</div>

## Backends { #support-at-a-glance }

<div class="us-full" markdown>

| Backend | Runs | Renderers | Package |
| --- | --- | --- | --- |
| [MuJoCo](backends/mujoco.md) | physics + render | `gl`, `filament` | `unienv-sim-mujoco` |
| [MuJoCo Warp](backends/mujoco-warp.md) | physics + render | `raytrace` | `unienv-sim-mjwarp` |
| [MJX](backends/mjx.md) | physics | – | `unienv-sim-mjx` |
| [Genesis](backends/genesis.md) | physics + render | `raster`, `batch`, `nyx` | `unienv-sim-genesis` |
| [Isaac Lab](backends/isaac-lab.md) (Newton or OvPhysX) | physics + render | `ovrtx`, `warp`, `optix` | `unienv-sim-isaaclab` |
| [Blender](backends/blender.md) | render | Cycles, EEVEE | `unienv-sim-blender` |

</div>

Support varies by feature. The [support matrix](backends/support-matrix.md) shows each backend's declared capabilities and latest conformance results.

## Three rules it keeps { #why-unienv-sim }

- **One description, one meaning.** A `SceneSpec` is plain data in SI units, Z-up, quaternions `wxyz`, joints in the asset's canonical order. Each backend converts; a backend that can't express something raises instead of guessing.
- **Fail fast.** Backends declare their capabilities. A scene or node set that needs something a backend lacks fails when the world is composed, naming the backend and the feature, before the simulator is imported.
- **"Supported" means verified.** Every backend runs the same conformance kit, and the [support matrix](backends/support-matrix.md) is generated from the declarations and the kit's reports, never written by hand.
