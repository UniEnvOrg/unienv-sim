# Exporting Assets and Scenes

Exporting is first-class: you can write any asset, or a whole sampled scene, as a file another tool opens directly. Backends use the same exporters, lazily, through their [asset handles](../concepts/assets.md#lazy-per-role-handles).

## Asset targets

`asset.export(target, out_dir, role=None)` writes the canonical IR, with build-time overrides applied, and returns an `ExportResult`: the main `path`, every file written, a `LossReport` and diagnostics.

| Target | Writes | Content and key limits |
| --- | --- | --- |
| `mjcf` | `asset.xml` | A native MuJoCo 4 spec, compiled before writing: fixed tendons, sites, linear equalities, PBR texture layers. Mesh collision uses convex hulls; portable restitution maps to direct `solref` plus stiff `solimp` at the exported physics substep. Render-only MJCF stores the link hierarchy at its default pose without dynamic joints. |
| `urdf+glb` | `asset.urdf` + GLB meshes | A URDF tree with mimic joints, portable GLB visuals and collision geometry. URDF cannot encode loop closures, tendons, actuators or contact filtering. |
| `usd` | `asset.usda` | Z-up UsdPhysics and UsdPreviewSurface; cached simulator artifacts use binary `asset.usdc`. Both are reopened and validated. Tendons, couplings and backend-specific contact parameters are not authored. |
| `gltf` | `asset.glb` | Visuals only, at the default configuration. No articulation or physics. |
| `ir-json` | `asset.ir.json` + resources | The lossless canonical IR and its files, with original reference strings. Always both roles. `Asset.load` opens it. |

`role="physics"` leaves out visuals, textures and materials; `role="render"` leaves out collision geometry, inertia and actuators. `role=None` writes both.

The loss report lists everything a target dropped or approximated (`result.loss.entries`, each with a feature, the element and what happened; `result.loss.features()` for the distinct features). Read it before relying on an export in another tool.

## Scene export

```text
export_scene(scene, target, out_dir, env_id=0, seed=None) -> ExportResult
```

samples the scene as environment `env_id` would see it with `seed` (the same core sampler the worlds use), then writes:

| Target | Writes |
| --- | --- |
| `mjcf` | One MJCF with every entity, ready for MuJoCo's viewer |
| `usd` | One USD stage, for Isaac Sim, Omniverse or Blender |
| `urdf+glb` | `scene.json`, a placement manifest pointing to one URDF per entity (URDF has no scenes) |
| `ir-json` | `scene.json` with IR bundles, the sampled placements, and the editable scene document with its original distributions and all slot choices |

Manifest paths are relative to the manifest. Rigid scene export reports what it can't carry: deformables, splats and anisotropic object scale.

## Supplying your own files

A hand-tuned file for one backend is not an export: it is supplied with `Asset.load({...})`, checked against the canonical source, and used verbatim by that backend; see [Assets](../concepts/assets.md#one-file-or-one-per-backend). `handle.file(target)` returns the supplied file when its format matches the target, and a generated export otherwise. Generated handle files are cached under `$XDG_CACHE_HOME/unienv_sim/exports` (default `~/.cache/unienv_sim/exports`).

## Example

```python
--8<-- "examples/export_assets.py"
```

Output:

```text
mjcf      asset.xml      1 files, loss: ()
urdf+glb  asset.urdf     4 files, loss: ('actuator', 'body', 'collision_filter', 'contact_parameters', 'frame', 'joint_default', 'joint_pivot', 'joint_pivot_helper', 'unbounded_drive_transport')
usd       asset.usda     1 files, loss: ('actuator_transmission', 'angular_drive_gain', 'contact_parameter', 'joint_damping')
gltf      asset.glb      1 files, loss: ('actuator', 'collision', 'collision_filter', 'frame', 'inertia', 'joint')
ir-json   asset.ir.json  1 files, loss: ()
physics-only MJCF: asset.xml
scene mjcf      -> scene.xml
scene usd       -> scene.usda
scene urdf+glb  -> scene.json
scene ir-json   -> scene.json
supplied: True mujoco:physics ConsistencyReport(key='mujoco:physics', ok=True, problems=())
reference uses: *
```

To check exporters across many assets, with reimport parity and native loading, use the [asset corpus](asset-corpus.md).
