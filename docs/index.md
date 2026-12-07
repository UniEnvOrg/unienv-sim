# UniEnv Sim

UniEnv Sim (`unienv-sim`) gives simulated robot environments one scene description, one state, observation and action contract, and one control and visualization stack, whichever simulator runs them. It is built on [UniEnv](https://unienvorg.github.io/UniEnv/)'s World / WorldNode system, so a simulated environment is an ordinary UniEnv environment with typed, batched spaces.

It is built so the same task code can span:

- several simulators (today MuJoCo, MuJoCo Warp and Genesis), chosen when the world is built rather than in the task
- a physics backend paired with a separate renderer, or one backend doing both
- simulation and real robots, which share the per-environment schema of observations and actions
- state recorded on one backend and replayed or re-rendered on another

## Why UniEnv Sim

Wrapping many simulators behind one interface is easy to start and hard to keep honest. UniEnv Sim keeps three rules:

- **One description, one meaning.** A `SceneSpec` is plain data in SI units, Z-up, quaternions `wxyz`, joints in the asset's canonical order. Each backend converts; a backend that can't express something raises instead of guessing.
- **Fail fast.** Backends declare their capabilities. A scene or node set that needs something a backend lacks fails when the world is composed, naming the backend and the feature, before the simulator is imported.
- **"Supported" means verified.** Every backend runs the same conformance kit, and the [support matrix](backends/support-matrix.md) on this site is generated from the declarations and the kit's reports, never written by hand.

## Support at a glance

| Backend | Package | Roles | Status |
| --- | --- | --- | --- |
| [MuJoCo](backends/mujoco.md) | `unienv-sim-mujoco` | physics + render | Available. CPU physics (native batched stepping), classic GL and Filament renderers. |
| [Genesis](backends/genesis.md) | `unienv-sim-genesis` | physics + render | Available. Rigid physics on CUDA or CPU; raster, batch and Nyx renderers. |
| [MuJoCo Warp](backends/mujoco-warp.md) | `unienv-sim-mjwarp` | physics + render | Available. Batched CUDA physics and a ray tracer with Gaussian splats. |
| [MJX](backends/mjx.md) | `unienv-sim-mjx` | physics | Available. Batched JAX physics, with a pure rollout API and a stateful adapter. |
| [Isaac Lab](backends/isaac-lab.md) | `unienv-sim-isaaclab` | physics + render | Cycles and EEVEE; split or hosted render-only. |
| [Blender](backends/blender.md) | `unienv-sim-blender` | render | Cycles and EEVEE; split or hosted render-only. |

The core package also ships a [reference backend](backends/reference.md): a kinematic test double with no dynamics, used to test code and plugins without a simulator. It is not a simulator, so it is not listed above.

The [support matrix](backends/support-matrix.md) lists each available backend's declared capabilities and its latest conformance results.

## Start here

<div class="grid cards" markdown>

-   :material-rocket-launch-outline: **Getting Started**

    ---

    Install UniEnv Sim and build a first scene on the reference backend and on MuJoCo.

    [Open the guide](getting-started.md)

-   :material-shape-outline: **Concepts**

    ---

    Scenes, assets, state, worlds and renderers, nodes, controllers, visualization and plugins.

    [Browse the concepts](concepts/index.md)

-   :material-book-open-page-variant-outline: **Guides**

    ---

    Import and export assets, control an end effector, draw debug geometry, record, write a backend.

    [Browse the guides](guides/index.md)

-   :material-code-braces: **API Reference**

    ---

    The generated module reference for `unienv_sim` and `unienv_sim_mujoco`.

    [Open the API reference](api/index.md)

</div>

## Package map

| Area | What it covers | Key modules |
| --- | --- | --- |
| Scene | `SceneSpec`, entity specs, distributions, slots, the scene sampler | `unienv_sim.scene` |
| Assets | Asset IR, importers, exporters, overrides, diagnostics, the asset corpus | `unienv_sim.assets` |
| State | Field names, levels, state spaces, the compatibility rule, forward kinematics | `unienv_sim.state` |
| Worlds | `SimWorld`, `Renderer`, capabilities, `make_world`, `make_env`, the render pipeline | `unienv_sim.world` |
| Nodes | Joint state, link poses, joint targets, cameras, tasks | `unienv_sim.nodes` |
| Control | The standard end-effector controller and IK solvers | `unienv_sim.controllers` |
| Components | Versioned contracts for backend-only features (contacts, body properties, ...) | `unienv_sim.components` |
| Visualization | Debug drawing, the depth-aware overlay, the browser viewer, remote frames | `unienv_sim.viz` |
| Plugins | `BackendSpec`, discovery and resolution | `unienv_sim.plugins` |
| Conformance | The pytest conformance kit and its JSON report | `unienv_sim.conformance` |

## Reading order

1. Read [Getting Started](getting-started.md).
2. Read [Scene Description](concepts/scene-description.md), [State](concepts/state.md) and [Worlds and Renderers](concepts/worlds-and-renderers.md).
3. Pick the guides for your task: [End-Effector Control](guides/eef-control.md), [Debug Drawing and the Viewer](guides/debug-drawing-and-viewer.md), [Importing Assets](guides/importing-assets.md).
4. To add a simulator, read [Plugins](concepts/plugins.md) and [Writing a Backend Plugin](guides/writing-a-backend.md).

The [design document](design/index.md) explains the decisions behind all of this, including the parts that are planned but not built yet.
