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
| `ir-json` | `asset.ir.json` + resources | The canonical IR and its files, with original reference strings in lossless mode. Always both roles. `Asset.load` opens it. |

`role="physics"` leaves out visuals, textures and materials; `role="render"` leaves out collision geometry, inertia and actuators. `role=None` writes both.

The loss report lists everything a target dropped or approximated (`result.loss.entries`, each with a feature, the element and what happened; `result.loss.features()` for the distinct features). Read it before relying on an export in another tool.

## Export quality presets

`visual_quality` caps visual mesh detail and texture resolution. `collision_quality`
caps collision mesh detail independently. Each accepts `lossless` (the default),
`ultra`, `high`, `medium`, or `low`.

```sh
pip install 'unienv-sim[export-quality]'
```

```python
from unienv_sim import ObjectSpec, SceneSpec, make_world
from unienv_sim.assets import Asset, export_scene

mug = Asset.load("mug.usd")
mug.export("mjcf", "out/mug", visual_quality="medium", collision_quality="high")

scene = SceneSpec(
    control_dt=0.02,
    visual_quality="medium",
    objects=[ObjectSpec("mug", mug, collision_quality="high")],
)
export_scene(scene, "usd", "out/scene")
world = make_world(scene, physics="mujoco")
```

World and scene export factories accept keyword arguments to override scene-wide
quality (`make_world` also accepts these keys in its `options` mapping). Robots,
objects and individual slot choices can override either setting; `None` inherits
that setting from the scene. Explicit `lossless` on an entity overrides a reduced
scene default. Pose, scale and runtime overrides are otherwise independent of
quality. A runtime backend that scales a cached asset after loading measures
its quality caps in asset metres, before placement-time scaling.

| Preset | Visual triangles/cm² (object minimum) | Visual shape error | Texture pixels/m (minimum long side) | Collision corners/piece | Collision shape error |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ultra` | 200 (20,000) | 0.5% | 16,384 (512 px) | 64 | 1% |
| `high` | 50 (5,000) | 1% | 8,192 (256 px) | 48 | 2% |
| `medium` | 10 (2,000) | 2% | 4,096 (256 px) | 24 | 4% |
| `low` | 2 (500) | 4% | 2,048 (256 px) | 12 | 8% |

- **Visual meshes:** density caps in triangles per cm² share one minimum budget
  per entity, distributed by surface area across its meshes and links. The
  simplifier weights source UVs and normals, carries them over at surviving
  vertices, keeps split attributes separate, and locks sharp creases with
  continuous attributes (10° at `ultra`/`high`, 20° at `medium`/`low`).
  Collapsed triangles are removed, then candidates are checked for overturned
  faces and sampled two-way surface distance. Nearby faces are considered so
  the opposite side of a thin wall cannot by itself trigger a flip failure.
  The size reference is the rest-pose bounding-box diagonal. The triangle
  count is a target: a valid reduction can stop above it to preserve detail.
- **Textures:** the cap is the preset's pixels per metre times the square root
  of the mapped surface area for each shared texture. Only oversized textures
  are downscaled. The long side rounds down to a power of two, and the short
  side is scaled proportionally. Resampled normal maps are renormalized and
  written losslessly; destination file formats are unchanged.
- **Collision:** convex pieces stay separate. The largest distance from the
  original solid hull to the reduced solid hull is checked in metres. Static
  triangle colliders use the collision preset's triangle density and error cap (`static=True` for a
  standalone export, or a fixed root in a scene). Dynamic triangle colliders
  and primitive shapes are unchanged. MuJoCo still represents ordinary mesh
  contacts as convex hulls. Backend-generated USD decomposition is not reduced
  because the exported USD does not contain those cooked pieces.

When a triangle-mesh reduction fails validation, or a convex piece cannot
meet both caps, it retries from the source at each higher tier, ending at
`lossless`. The loss report names each edited mesh or texture, gives the
effective tier, before/after
counts or dimensions and measured error. A fallback that keeps the original
mesh is informational (`EXPORT_QUALITY_FALLBACK` in `result.diagnostics`), not
a loss. Texture caps still use the requested visual tier.

No preset adds detail. Mass, center of mass and inertia are taken from the
unreduced geometry. Both presets
are part of the generated cache key. Native source files continue to load
natively unless the requested quality actually reduces something that role uses.
Asset release verification and publication require lossless exports.

`proxy_visuals=True` (or `handle.proxy(target)`) still drops textures for a
physics viewer. It now uses the visual `low` cap instead of replacing detail
with a convex hull or a box. Legacy proxy calls without the extra still work:
they strip textures and report that mesh reduction was skipped. Explicit
non-lossless settings require the extra.

The extra uses the MIT `meshoptimizer` binding. The pinned `0.2.30a0`
release is an alpha (no stable release exposes the same bindings). It builds
from source and requires a C++ compiler on every platform: PyPI has no Linux,
macOS or Windows wheels for Python 3.10–3.12. Linux x86-64/Python 3.12 was verified; macOS,
Windows and the other Python versions were not run for this change.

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
