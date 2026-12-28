# Reference backend

The reference backend ships with the core package (`unienv-sim`) and needs no simulator. It exists to exercise the contracts: the core's own tests, the conformance kit's fixtures, documentation examples, and task or plugin code before a simulator is available.

It registers two backends:

| Name | Roles | Class |
| --- | --- | --- |
| `reference` | physics + render (fused) | `unienv_sim._reference.backend:ReferenceWorld` |
| `reference-camera` | render only | `unienv_sim._reference.backend:ReferenceRenderer` |

## What it does

- **Physics** is a deterministic kinematic integrator, not a simulator. A position target is reached in one control step, a velocity target is integrated, an effort target is integrated twice; joint limits and scalar couplings are applied. There are **no contacts, no gravity and no dynamics**: a dropped box does not fall.
- **Rendering** uses NumPy on CPU and returns host arrays. It draws box visuals with a small ray caster and other links as single points at their origins. Variants: `points` (colored by segmentation id) and `flat` (white silhouettes). It produces RGB, metric depth and `seg_entity`, `seg_link` and `seg_class` with canonical IDs. It does not offer `seg_visual`: non-box visuals are approximated as link-origin points.
- **Slots** support `park` and `reload` modes; **masked reload** is supported.
- It does not fill `body_pose`, so link poses come from the core's forward kinematics. It implements the controller L1 state hooks.
- It accepts one physics option, `timestep` (default: `control_dt`).
- Cameras need explicit `Intrinsics`.

`MemoryAsset` (in `unienv_sim._reference.backend`) wraps an authored IR without any file import or export. For most uses, `Asset(ir)` from `unienv_sim.assets` does the same.

## Using it

```text
world = make_world(scene, physics="reference", num_envs=4)                          # fused
world = make_world(scene, physics="mujoco", render="reference-camera", num_envs=4)  # as a separate renderer
```

[Getting started](../getting-started.md) builds a complete environment on it. [Writing a backend plugin](../guides/writing-a-backend.md) uses it as the model for a new backend: its source, `packages/unienv-sim/src/unienv_sim/_reference/`, is the shortest complete implementation of both roles.

## Conformance

The reference backend runs the full kit. Its tests skip what it does not claim (tendons, loop closures, components, a separate debug pass); `reference-camera` is exercised through the kit's split-pairing tests of `reference`. It declares `purpose="testing"` in its `BackendSpec`, so it is never part of drift comparisons and is listed under [testing backends](support-matrix.md#testing-backends), not in the matrix of simulators.
