# Concepts

UniEnv Sim is easiest to understand as five layers, each written once and shared by every backend:

1. A **scene description** (`SceneSpec`) says what is in the world, as plain data.
2. **Assets** turn robot and object files into one intermediate representation (IR), and back into whatever format each backend loads.
3. A **world** (`SimWorld`, the physics role) owns the simulator and exposes one batched **state** dictionary; **renderers** (the render role) turn states into camera images.
4. **Nodes** (observations, actions, controllers, tasks) are views over the world's state; **components** add the features only some backends have.
5. **Plugins** declare backends and their capabilities; the **conformance kit** checks that they keep the contracts.

![Layered architecture](../design/img/architecture.svg)

| Page | Read it to learn |
| --- | --- |
| [Scene Description](scene-description.md) | Specs, distributions, `resample_on`, object slots, JSON |
| [Scene Composition](scene-composition.md) | Node contributions, scene freeze and ownership |
| [Native Elements](native-elements.md) | Backend-specific contributions installed before compile |
| [Sensor Nodes](sensors.md) | Portable sensor contracts and native versus derived readings |
| [Assets](assets.md) | One IR from any format, overrides, the canonical IR JSON, per-role exports, diagnostics |
| [State](state.md) | The nested state dictionary, generalized coordinates, levels, the compatibility rule |
| [Worlds and Renderers](worlds-and-renderers.md) | Physics and render roles, fused and paired backends, the render pipeline |
| [Feature Parity](feature-parity.md) | Rule categories, eligibility, build evidence, and output metadata |
| [Lighting and Alternatives](lighting-and-alternatives.md) | Typed lights, backgrounds and domes; renderer-specific choices and fallbacks |
| [Nodes and Components](nodes-and-components.md) | Generic nodes, tasks and success, components, native nodes |
| [Controllers](controllers.md) | Joint targets and the standard end-effector controller |
| [Visualization](visualization.md) | Opt-in debug drawing, the overlay, the browser viewer |
| [Plugins](plugins.md) | Backend specs, entry points, discovery and resolution rules |
| [Conformance](conformance.md) | What the kit checks and what its report says |
| [Batching](batching.md) | Always batched, masks, and bridging to unbatched real-robot code |

The [design document](../design/index.md) covers the same ground with the reasoning and the planned parts. These pages describe what exists on `main`.
