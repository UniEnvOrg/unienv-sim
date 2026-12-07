# Plugins

Every backend is a plugin, first-party or not. The MuJoCo backend lives in this repository, but as its own package (`unienv-sim-mujoco`) registered through the same entry point an outside package would use. So the plugin API can't fall behind what the built-in backends need, and a new simulator can be added from an external package with no change to the core.

![Plugin discovery and resolution](../design/img/plugin-discovery.svg)

## Extension points

Each is a Python entry-point group. A package may provide any subset.

| Entry-point group | Key → value | Registered on `main` |
| --- | --- | --- |
| `unienv_sim.backends` | backend name → a `BackendSpec` | `reference`, `reference-camera` (core), `mujoco` (`unienv-sim-mujoco`), `genesis` (`unienv-sim-genesis`), `mjwarp` (`unienv-sim-mjwarp`) |
| `unienv_sim.components` | `"<backend>:<Kind>"` → a component, or an override of a generic node, for a backend the package doesn't own | none |
| `unienv_sim.asset_importers` | format → importer | `urdf`, `mjcf`, `usd`, `gltf` |
| `unienv_sim.asset_exporters` | target → exporter returning files and a loss report | `mjcf`, `urdf-glb`, `usd`, `gltf`, `ir-json` |
| `unienv_sim.solvers` | name → IK solver for the controller nodes | `portable`, `pyroki`, `numpy-dls` |

## The backend spec

A backend's spec module must import nothing heavy, so `python -m unienv_sim backends` can list every installed backend, its capabilities, components and contracts without importing any simulator. Classes are given as `"module:attr"` strings and imported only when `make_world` needs them. This is the MuJoCo backend's spec, in full. Its render role lists two variants, `gl` and `filament`, and gives each its own capability table through `variants`:

```python
--8<-- "packages/unienv-sim-mujoco/src/unienv_sim_mujoco/spec.py"
```

And its registration, in the package's `pyproject.toml`:

```toml
[project.entry-points."unienv_sim.backends"]
mujoco = "unienv_sim_mujoco.spec:BACKEND"

[project.optional-dependencies]
sim = ["mujoco>=4.0.1,<5"]   # the simulator itself: only where it is hosted
```

| `BackendSpec` field | Meaning |
| --- | --- |
| `name` | The global backend name; it must match the entry point name |
| `contracts` | Contract name → supported version range, e.g. `{"World": ">=1,<2"}` |
| `physics` | `PhysicsRole(world, capabilities, asset_targets, components={}, overrides={}, world_type="world")` |
| `render` | `RenderRole(renderer, capabilities, asset_targets, components={})`; for a fused backend, `renderer` is the same class as `world` |
| `families` | Families for asset source keys, e.g. `("mujoco",)` |
| `hosting` | `Hosting(python, extras, docker)`: what hosting the simulator needs |
| `native_handle` | Documentation of what `world.native` is |
| `purpose` | `"simulator"` (default) or `"testing"` for contract test doubles such as the built-in reference backend; testing backends are left out of the support matrix and drift comparisons |

`world_type="funcworld"` (a functional world used through UniEnv's `FuncWorldBasedWorld`) is part of the spec, but `make_world` raises `NotImplementedError` for it on `main`.

## Resolution rules

| Situation | Behavior |
| --- | --- |
| Two packages register the same backend name | Error at discovery, naming both distributions |
| Two providers of `"<backend>:<Kind>"` | Error, unless the user picks one with `impl="<distribution>"` or `[components] "<backend>:<Kind>" = "<distribution>"` in `unienv_sim.toml` in the working directory. No hidden priority. |
| A generic node with an override available | The override is used; `impl="generic"` forces the generic node |
| A plugin's World or Renderer contract doesn't match the core | The backend is listed but disabled, with the reason. A mismatched component contract disables only that component. |
| A scene needs a capability the backend doesn't declare | `make_world` fails before importing the simulator, naming the backend and the capability |
| A task uses a component the backend doesn't have | `resolve_component` fails, listing the installed backends that provide it |
| Experiments without packaging | `unienv_sim.plugins.register(spec)` at runtime, with the same checks; listed as `unregistered` |
| Disabling a plugin | `UNIENV_SIM_DISABLE=name,distribution`; nothing from it is imported, not even its spec module |

The core's contract versions on `main` are all `1.0`: `World`, `Renderer`, and one per component kind (`Contact`, `IMU`, `BodyProperties`, `Deformables`, `Particles`, `VisualMaterials`).

## Inspecting installed plugins

```bash
python -m unienv_sim backends
```

lists each backend with its distribution and version, whether it is enabled (or why not), and its declared capabilities, components and contracts. From Python, `unienv_sim.plugins.backends()` returns the same as `BackendStatus` objects, and `get_backend(name)` returns an enabled backend's spec.

See [Writing a Backend Plugin](../guides/writing-a-backend.md) for a complete walkthrough.

## What is planned

`make_world(..., physics_host=..., render_host=...)` for backends hosted in another environment (`python -m unienv_sim host <backend>` as a UniEnv `RemoteServer`), and functional worlds, are designed (see the [design document](../design/index.md#plugins)) but raise `NotImplementedError` on `main`.
