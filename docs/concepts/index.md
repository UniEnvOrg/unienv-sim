# Concepts

UniEnv Sim is easiest to understand as five layers, each written once and shared by every backend:

1. A **scene description** (`SceneSpec`) says what is in the world, as plain data.
2. **Assets** turn robot and object files into one intermediate representation (IR), and back into whatever format each backend loads.
3. A **world** (`SimWorld`, the physics role) owns the simulator and exposes one batched **state** dictionary; **renderers** (the render role) turn states into camera images.
4. **Nodes** (observations, actions, controllers, tasks) are views over the world's state; **components** add the features only some backends have.
5. **Plugins** declare backends and their capabilities; the **conformance kit** checks that they keep the contracts.

![Layered architecture](../design/img/architecture.svg)

New here? Read [Scene description](scene-description.md), [State](state.md) and [Worlds and renderers](worlds-and-renderers.md) first.

## Scenes

| Page | Read it to learn |
| --- | --- |
| [Scene description](scene-description.md) | Specs, distributions, `resample_on`, object slots, JSON |
| [Scene composition](scene-composition.md) | Node contributions, scene freeze and ownership |
| [Assets](assets.md) | One IR from any format, overrides, the canonical IR JSON, per-role exports, diagnostics |
| [Procedural objects](procedural-objects.md) | Generated objects such as sponges, cups, mugs and bowls |
| [Lighting and alternatives](lighting-and-alternatives.md) | Typed lights, backgrounds and domes; renderer-specific choices and fallbacks |

## Simulation

| Page | Read it to learn |
| --- | --- |
| [Worlds and renderers](worlds-and-renderers.md) | Physics and render roles, fused and paired backends, the render pipeline |
| [State](state.md) | The nested state dictionary, generalized coordinates, levels, the compatibility rule |
| [Batching](batching.md) | Always batched, masks, and bridging to unbatched real-robot code |
| [Feature parity](feature-parity.md) | Rule categories, eligibility, build evidence, and output metadata |

## Nodes and control

| Page | Read it to learn |
| --- | --- |
| [Nodes and components](nodes-and-components.md) | Generic nodes, tasks and success, components, native nodes |
| [Sensor nodes](sensors.md) | Portable sensor contracts and native versus derived readings |
| [Controllers](controllers.md) | Joint targets and the standard end-effector controller |
| [Native elements](native-elements.md) | Backend-specific contributions installed before compile |

## Tools and extension

| Page | Read it to learn |
| --- | --- |
| [Visualization](visualization.md) | Opt-in debug drawing, the overlay, the browser viewer |
| [Plugins](plugins.md) | Backend specs, entry points, discovery and resolution rules |
| [Conformance](conformance.md) | What the kit checks and what its report says |

The [design document](../design/index.md) covers the same ground with the reasoning and the planned parts. These pages describe what exists on `main`.
