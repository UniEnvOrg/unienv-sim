# Writing a Backend Plugin

A new simulator is added from its own package, with no change to the core. This walkthrough builds a minimal physics backend, `teleport`, registers it, uses it with the generic nodes, and runs the conformance kit on it. It follows the shape of the core's [reference backend](../backends/reference.md) (`packages/unienv-sim/src/unienv_sim/_reference/`), which is the shortest complete implementation of both roles; read it next.
See the [Adapter API](../design/adapter-api.md) for composer inputs, binding lifetimes, and shared helpers.


What you write:

1. **A World** (the physics role): build the scene, step it, read and write state, set actuator targets, keep the index maps. That alone gives joint state, link poses, end-effector control, tasks, recording and the viewer, and lets any existing renderer render it. Or **a Renderer** (the render role): build visuals, `sync()`, `render()`; it can then render any existing physics backend.
2. **Components** for what only your simulator offers (contacts, body properties, ...), optional.
3. **A spec module and one entry point.**
4. **Conformance**: run the kit and ship its report.

## The backend

`teleport` reaches position targets in one step: no contacts, no dynamics, no rendering. It is small enough to read in one go:

```python
--8<-- "examples/teleport_backend.py"
```

### The World hooks

`SimWorld` implements UniEnv's World lifecycle; you implement the hooks it calls:

| Hook | Called | Must |
| --- | --- | --- |
| `__init__(scene, *, num_envs, device, seed, options)` | By `make_world` | Call `super().__init__`, reject unknown `options`, set `world_timestep` (your step times substeps; it must divide `control_dt`), and set `backend` if your arrays are not NumPy |
| `build(scene, sample, physics_assets, visual_assets, roles)` | Every full reload | Add every entity, from the lazy asset handles (`physics_assets[name].ir`, or `.file("mjcf")` for an export your simulator loads). Don't compile yet. |
| `prepare(mask)` | Reload stage 2 | Optional: what can exist before compiling (spawn, clone) |
| `compile()` | After reload | Compile or start. Afterwards `state_space` and `index` are final. |
| `state(mask)` / `state_space` | Any time after compile | Return the nested state dictionary and the `DictSpace` describing it. `entity_state_space(ir, n)` builds the canonical space of one entity, with joint slices, units and frames in its metadata. |
| `write_state(fields, mask)` | Resets, replays, the core's initial state | Write any subtree for the selected rows. Recompute derived fields. |
| `set_actuator_targets(entity, kind, values, actuator_ids, mask)` | Action nodes | Targets per canonical actuator id |
| `step()` | Every physics step | Advance every environment; return the elapsed time |
| `index` | Nodes | `EntityIndex(joint_names, body_names, native_joint_ids, native_body_ids)` per entity: your permutation between canonical and native order |
| `native` | Native nodes | Your simulator's own handle |

Optional hooks: `reset_envs(mask)` (clear warm starts and contact caches), `apply_reset_sample(sample, mask)` (apply reset-time non-state fields such as masses), `reload_envs(sample, mask)` (with the `masked_reload` capability), `park_slot_choice(slot, choice, pose, mask)` (park-mode [object slots](../concepts/scene-description.md#object-slots)), `seed_rng(seeds, mask)` (with `seeding="global"` or `"per_env"`).

For park slots, `write_state` must park every inactive choice on the selected rows, even on the first write after build. A choice of `-1` parks them all. Preserve the saved variant state for later switches, and leave unselected rows untouched. The core resets slots through this same write; it does not call `park_slot_choice` again for each inactive variant.

The core does the rest: it samples the scene per environment, writes the sampled initial state through `write_state` after compile and on every reset, computes `body_pose` by forward kinematics when you don't fill it, and checks capabilities before your module is imported.

Declare object slots with `PhysicsCapabilities.slot_modes` (replaces the `heterogeneous_slots` flag;
use `"native"` in the set to advertise that mode). An empty set means no slots. Declare a path in
`per_env_overrides` only if the adapter applies row-packed draws at build and updates selected rows
on reset (and on masked reload if supported), without rebuilding. Use the canonical bindings from
`world.sampled_overrides(sample, asset_key)` rather than separately interpreting regex overrides.
See the [override support table](asset-overrides.md#distributions-in-overrides).


### Canonical order

State is always in the asset IR's canonical joint and body order, whatever your simulator's native order is. Keep the permutation in `index`, apply it in `state` and `write_state`, and the generic nodes, IK solvers and other backends will agree with you. The kit checks this against forward kinematics.

### Controller state

The generic `EEFPoseController` keeps an IK warm start that can be recorded and restored as optional L1 state. To expose it, wrap your space and state with the base class helpers, outside your native caches:

- `state_space`: return `self.overlay_controller_space(native_space)`.
- `state(mask)`: return `self.overlay_controller_state(native_state, mask)`.
- `write_state(fields, mask)`: start with `fields, commit = self.stage_controller_write(fields, mask)`, write the remaining native fields, then call `commit()` once the native write succeeded.

Backends without these hooks can run the controller, but can't record or restore its warm start; the kit skips that test with the reason.

## The spec and its registration

The spec module must import nothing heavy, never the simulator: `python -m unienv_sim backends` loads it to list your backend. Give classes as `"module:attr"` strings, and declare honestly what your backend can do, since `make_world` and the support matrix trust it. The [Plugins](../concepts/plugins.md#the-backend-spec) page lists every field.

In a package, register the spec with an entry point and put the simulator in an extra:

```toml
[project.entry-points."unienv_sim.backends"]
teleport = "unienv_sim_teleport.spec:BACKEND"

[project.optional-dependencies]
sim = ["my-simulator>=1.0"]    # installed only where the simulator runs
```

For experiments, `register(BACKEND)` registers a spec at runtime with the same checks; it is then listed as `unregistered`.
Installed entry-point and version metadata are cached per import search path. Normal wheel installs,
upgrades and removals change an import directory and invalidate the cache. Use
`unienv_sim.plugins.refresh_plugins()` for in-place metadata edits that do not change that directory.
Runtime registrations and `UNIENV_SIM_DISABLE` changes are applied immediately.

## Using it

```python
--8<-- "examples/custom_backend.py"
```

Output:

```text
unregistered True
tcp at reset: [0.5  0.   0.65]
joints: [[0.0, 0.0], [-0.5, 0.5]]
tcp:    [[0.49799999594688416, 0.0, 0.6790000200271606], [0.46000000834465027, 0.0, 0.824999988079071]]
teleport -> mujoco: True
```

Nothing in the nodes knows about `teleport`. The link poses come from the core's forward kinematics, and the state space matches MuJoCo's, so states recorded on either can be written to the other.

## Running the conformance kit

An installed backend is checked with `pytest --pyargs unienv_sim.conformance --backend <name>`. A runtime-registered one has to be registered before the kit collects its tests; `teleport_backend.py` does that in a `pytest_configure` hook, so it can be loaded as a pytest plugin with `-p`:

```bash
PYTHONPATH=examples pytest -p teleport_backend --pyargs unienv_sim.conformance \
  --backend teleport --report teleport.json -rfs
```

```text
FAILED test_world.py::test_generic_nodes_and_slots[teleport-split] - ValueError: Backend 'teleport' does not implement park-mode slots
FAILED test_world.py::test_reload_slot_is_batch_wide_and_immutable_until_reload[teleport]
SKIPPED [1] .../test_capabilities.py:14: tendons not claimed
SKIPPED [1] .../test_capabilities.py:53: loop closures not claimed
SKIPPED [1] .../test_components.py:15: Contact not claimed
SKIPPED [1] .../test_components.py:48: BodyProperties not claimed
SKIPPED [1] .../test_controllers.py:59: backend does not publish optional controller L1 state
SKIPPED [2] .../test_drift.py:80: drift requires two backends
SKIPPED [6] .../test_render.py: backend has no renderer
SKIPPED [1] .../test_world.py:44: backend has no fused renderer
2 failed, 9 passed, 14 skipped
```

The report is the to-do list. State round trips, canonical order, masks, seeding, planar and floating joints and the controller contract already pass. Object slots are not a capability a backend can decline: every physics backend must support them, so the next step is `park_slot_choice` and slot-aware `state` / `write_state`, as in the reference backend. The skips are honest: they name what `teleport` doesn't claim.

When the kit passes, commit its JSON report with your release; see [Running the Conformance Kit](running-conformance.md).

## Adding a renderer

A render role is a `Renderer` subclass: `build(...)` (the same signature; load `visual_assets` and key visuals by canonical link name), `sync(state, mask)` (take `body_pose` per link; the core supplies it by forward kinematics if the physics side doesn't), `render(requests, mask)` (every requested camera output once, for the selected rows). Declare `RenderCapabilities` with your variants and outputs, and, if you can draw debug geometry in a separate pass that never reaches `rgb`, implement `draw_debug` and declare `debug_draw_separate_pass`. A fused backend uses one class for both roles, and gives `PhysicsRole.world` and `RenderRole.renderer` the same path. `ReferenceRenderer` in the reference backend is a complete example.

Declare `RenderCapabilities.output_devices` for native image arrays and `graphics=(Graphics(...),)` for drawing hardware. For example, a CUDA renderer that copies images to NumPy declares `output_devices=("cpu",)` and chooses a graphics entry such as `Graphics("warp", ("nvidia:cuda",), ("nvidia:cuda",))`. Mark only paths exercised by conformance as verified. The composer sets `Renderer.graphics_paths` and `Renderer.render_options` before build. An optional lazy `RenderRole.graphics_setup` can check availability or configure a loader before native imports.

When ranked asset sources differ between variants of a backend, the core shares the physics instance with one variant group and starts standalone render instances for the others. A fused renderer can name an explicit `RenderRole.standalone_renderer` factory; otherwise the core calls `RenderRole.renderer` without a physics scene. Declare `RenderRole.native_asset_features` only for appearance features the renderer actually preserves from the original file (e.g. `mdl_material` for a native MDL-capable USD loader). A converted export cannot recover importer loss.

For segmentation, declare the geometric levels you can supply in `RenderCapabilities.seg_levels` and the corresponding `seg_*` outputs in `outputs` (including `seg_class` if you can supply link or visual IDs). Before `build()`, the core provides `self.segmentation` with IDs keyed by asset key, canonical link and canonical IR visual. Bind native IDs to that table. Return `int32` IDs with `0` for background; the pipeline requests at most one geometric level per camera and variant, and derives requested coarser levels and semantic classes on the array's device. Scene entity names and slot choice asset keys are distinct: for example, the choice asset key `target/mug` maps to the entity `target` and its own links such as `target.mug/body`.

## Adding components

Subclass a contract from `unienv_sim.components` (for example `Contact`), keep its `kind` and `contract_version`, and list it in `PhysicsRole.components` (or `RenderRole.components`) as `{"Contact": "my_pkg.components:Contact"}`, with the contract version range in `BackendSpec.contracts`. To add a component to a backend you don't own, register it under `"<backend>:<Kind>"` in the `unienv_sim.components` entry-point group. The kit tests every claimed component against its contract.
