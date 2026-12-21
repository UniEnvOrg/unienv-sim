# Importing Assets

`Asset.load(path)` is the usual entry point: it picks an importer by file type, builds the [asset IR](../concepts/assets.md) and keeps the diagnostics. This guide uses the importers directly, which return everything an import produced.

## Importers

```text
result = get_importer("urdf").load(Path("robot.urdf"))      # or "mjcf"
result.ir            # AssetIR
result.diagnostics   # tuple of Diagnostic, in source order
result.loss          # LossReport: what the conversion dropped or approximated
```

| Format | Importer | Requirements |
| --- | --- | --- |
| URDF | `get_importer("urdf")` | None. The `mesh` extra computes missing inertials from collision meshes. |
| MJCF | `get_importer("mjcf")` | The `mjcf` extra (MuJoCo 4). The model is compiled by MuJoCo's own `MjSpec` loader, so defaults, includes and asset paths resolve exactly as in MuJoCo. |
| USD | `get_importer("usd")` | The `usd` extra. Reads UsdPhysics, UsdPreviewSurface, OmniPBR and OmniGlass from the composed stage. |
| glTF / GLB | `get_importer("gltf")` | The `mesh` extra. The default scene becomes one rigid, file-backed asset. |
| OBJ, STL, PLY, DAE, OFF | `get_importer("obj")` etc. | The `mesh` extra. Imports one rigid link; pass `mesh=MeshImport(...)` for units, up axis, collision and mass settings. |

```python
from unienv_sim import Asset, MeshImport

mug = Asset.load("mug.obj", mesh=MeshImport(up="y", unit=0.001, mass=0.3))
```

The default collision is a convex hull. Install `unienv-sim[mesh-decomposition]`
for `collision="convex_decomposition"`. For static authored triangle collision,
use `collision="mesh"` with `ObjectSpec(fixed=True)`; a backend may still require
a convex representation. `collision="none"` makes an asset without contacts.
Inertia is integrated over a closed solid, with a reported convex-hull fallback
if the surface is open. See [loose meshes](../design/index.md#loose-meshes-as-assets)
for the format and cache details. A splat PLY belongs in `SplatSpec`, not `Asset.load`.

For physics in MuJoCo, a USD `convexDecomposition` request or an imported glTF
scene that requests decomposition without supplying pieces is realized on CPU
with `unienv-sim[mesh-decomposition]`. The MuJoCo export preserves the collider's
pose, contact parameters and masks on each piece, and does not change authored
mass properties. Identical geometry and tool settings reuse the cached pieces.
`MJCF_COLLISION_DECOMPOSED` and the build report record the piece count and tool
settings as an approximation, including on cache hits. If CoACD is unavailable
or cannot produce usable pieces, the build fails instead of silently using a
single hull. Pre-authored convex pieces do not use CoACD; prefer these when
simulators must share exactly the same collision geometry.

How MJCF maps onto the IR: the compiled world body becomes the root link. Geoms with nonzero contact masks are collision geometry; geoms in the default-visible groups 0–2 with nonzero alpha are visuals; a geom can be both. Zero-mass frames and synthetic intermediate links (for bodies with several joints) have no `Inertial`. Elements without a portable equivalent are reported, never silently converted into different constraints or drives.

## SimReady USD materials

The USD importer reads `OmniPBR.mdl` inputs without executing MDL. It prefers
these inputs to a potentially stale `UsdPreviewSurface` on the same material;
`pbr_needs_sync` is diagnostic only. When Preview supplies a missing or
inaccessible channel, uses a different UV primvar, or the MDL transform cannot
be baked, the whole material stays on Preview (`omnipbr_preview_fallback`).
Other than OmniPBR and OmniGlass, MDL shaders still use Preview when available.

OmniPBR uses the mesh's `st` coordinates, rotating clockwise about the origin
before scale and translation. The importer applies tint and brightness, chooses
roughness and metalness maps at influence ≥ 0.5 (intermediate blends are
reported approximations), and includes occlusion only for positive
`ao_to_diffuse`. An explicit `enable_emission=false` disables emission.
Otherwise, non-black Preview emission or an emissive texture takes precedence.
If neither exists, an enabled OmniPBR shader supplies colour × intensity and
its emission texture. The importer preserves HDR values for renderer tone mapping.
Bump strength, tangent flips, albedo addition and desaturation are not baked.

The importer also reads `OmniGlass.mdl` as data, with the same `st` and UV
transform rules. It prefers OmniGlass to Preview, but falls back per material
if a required texture cannot be read (`omniglass_preview_fallback`). Glass
has `transmission=1`, the authored index of refraction (`ior`), colour tint,
normal map and frosting roughness. An enabled ORM contributes only its green
roughness channel. `enable_opacity` controls cutout coverage independently:
a positive threshold gives a mask; zero keeps fractional coverage. Volume
absorption depth, thin-walled transport and tangent flips are not reproduced.

GLB carries transmission and IOR via `KHR_materials_transmission` and
`KHR_materials_ior` for Blender. MJCF (MuJoCo GL and Filament) and USD
PreviewSurface approximate transmission with tinted alpha blending, not
refraction. For colour-factor luminance `Y` (linear Rec. 709) and roughness
`r` (factor times mean map value), RGB is multiplied by `Y` and coverage by
`min(0.9, max(1 - Y², min(0.45, 0.25 + 0.75 r²)))`. Colour textures keep
their texels and alpha. USD PreviewSurface also receives `ior`. Renderers
without alpha support, including Genesis and Newton Warp, keep opaque tint.
Preview-only glass keeps the previous MJCF heuristic.

## Diagnostics

Every importer reports structured diagnostics, like a compiler:

| Field | Example |
| --- | --- |
| `severity` | `"info"`, `"warning"` or `"error"` |
| `code` | A stable code: `URDF_MISSING_INERTIAL`, `MESH_NOT_FOUND`, `JOINT_LIMIT_INVERTED`, `UNSUPPORTED_ELEMENT`, ... |
| `message`, `hint` | What happened, and what to do about it |
| file, line, column, element path | Where, e.g. `robot[@name='gripper']/joint[@name='slide']/limit[1]` |

`str(diagnostic)` prints `file:line:column: severity [CODE] message (element path) -- hint`, omitting the coordinates when they are unavailable. Recoverable problems are warnings with a stated fallback (an inverted limit is swapped; a missing inertial makes the link massless). Importers keep going so one run reports everything; if the asset can't be imported, they raise `AssetError`, whose `diagnostics` holds every finding gathered, never a bare traceback.

Invalid authored inertials are reported, not silently fixed. `repair_inertia(ir)` recomputes them from collision volumes when you opt in, and returns diagnostics for each change.

`validate_ir(ir)` runs the IR checks independently of any importer: a connected tree, unique names, valid inertia, ordered limits, referenced files that exist. It returns diagnostics; an empty tuple means the IR passed.

## Example

```python
--8<-- "examples/import_diagnostics.py"
```

Output (temporary paths shortened):

```text
/tmp/.../gripper.urdf:6:3: warning [URDF_MISSING_INERTIAL] no <inertial> or usable collision volume; link is massless (robot[@name='gripper']/link[@name='finger']) -- Add an explicit <inertial> block to control the dynamics.
/tmp/.../gripper.urdf:9:5: warning [JOINT_LIMIT_INVERTED] swapped inverted lower and upper limits (robot[@name='gripper']/joint[@name='slide']/limit[1]) -- Correct the lower and upper limit values.
loss: ('joint_limits',)
validation: []
AssetError: Cannot import broken.urdf
  /tmp/.../broken.urdf:1:55: error [MESH_NOT_FOUND] could not resolve 'meshes/a.obj' (robot[@name='broken']/link[@name='a']/visual[1]/geometry[1]/mesh[1]) -- Restore the file or fix its path relative to this URDF.
  /tmp/.../broken.urdf:1:22: warning [URDF_MISSING_INERTIAL] no <inertial> or usable collision volume; link is massless (robot[@name='broken']/link[@name='a']) -- Add an explicit <inertial> block to control the dynamics.
   error MESH_NOT_FOUND could not resolve 'meshes/a.obj'
   warning URDF_MISSING_INERTIAL no <inertial> or usable collision volume; link is massless
two_link_arm ['world', 'base', 'upper', 'lower'] ['bend', 'raise']
['.../examples/assets/arm.xml: info [MJCF_GEOM_CONVENTION] nonzero contact masks mark collision geoms; geoms in default-visible groups 0–2 with nonzero alpha are visual (a geom can be both); explicit contact pairs require separate support (mujoco/worldbody) -- Use contact masks and geom groups to separate visuals from collisions.']
```

Note the MJCF import's first link, `world`: the compiled world body is the root.

When placing a dynamic `ObjectSpec` (the default), the scene removes a single
fixed joint from an empty `world` link to the physical base. This covers both
a loose MJCF body without `<freejoint/>` and a URDF with an explicit world
weld. A sole URDF floating joint to an empty `world` also supplies the free
placement rather than adding six more degrees of freedom. The base floats
and internal joints stay intact. The initial `root_pose` is the sampled
object pose composed with the joint's local origin.
The build report records the removed weld and any offset. An occupied world
link, multiple branches, a hinge or slide to world, or an override in the
removed frame cannot be detached this way. Use `fixed=True` to preserve
the attachment, or author the moving subtree as a separate asset.

## Diagnostics through `Asset`

`Asset.load` raises the same `AssetError` when an import fails, and keeps the diagnostics of a successful one in `asset.diagnostics`, together with override diagnostics and the consistency findings of supplied per-backend files. `asset.export(...)` results carry them too.

## Ranked source files

Use [ranked alternatives](../design/index.md#ranked-alternatives) when one file
is not the best representation for every consumer. An option is a complete
source file, not a patch to another file.

```python
from unienv_sim import Alternative, Alternatives, Asset

sources = Alternatives(
    Alternative(100, "robot.usd", name="studio"),
    Alternative(50, "robot.urdf", name="portable"),
    Alternative(0, "robot.xml", name="mujoco"),
    overrides={"mujoco:physics": "mujoco"},
)
asset = Asset.load(sources, canonical_option="portable")
# Or Asset.load({"mujoco:physics": "robot.xml", "*": sources},
#               canonical_option="portable") to bypass ranking for that role.
```

The `canonical=` source key (default `"*"`) supplies the canonical IR and state
layout. If that key contains ranked options, the highest priority sets the
canonical IR unless `canonical_option=` names an option or gives its priority.
Consumer overrides never change that choice. The canonical file must be readable;
other ranked files are only read if a consumer actually tries them.

A source map selects its key before ranking: `backend.variant` → `backend:role`
→ `backend` → `family:role` → `family` → `*:role` → `*`. An explicit file at a
more specific key remains authoritative. Inside `Alternatives`, an override
pins an option by name or priority; otherwise the first loss-free option wins.
If no eligible option is loss-free, `select="fewest_fallbacks"` minimizes the
number of distinct subjects with baked, approximated, or dropped decisions, using priority to break ties; `select="priority"`
prefers the highest eligible priority. `fallback="strict"` disallows even
appearance-only fallbacks. Use installed consumer keys; unknown keys are errors.

Candidate kinematics are checked against the canonical IR. Physics candidates
also check dynamics, actuators and collision eligibility. The checked import
and requested target export classify losses by the same rules on every path.
Ranking refuses non-equivalent physics. A directly specified file or exact-key
map may use a supported physical approximation, including an omitted tuning
parameter recorded as `approximated`. Losses of kinematic or constraint
structure are errors on either physics path. Renderers use the canonical link
and frame poses without needing a solver tree. Hard adapter limitations remain
errors.
A verbatim MJCF physics load does not use the portable importer's losses as
conversion decisions. The names below are `LossEntry.feature` values, not diagnostic codes:

| Loss | Policy |
| --- | --- |
| `material`, `mdl_material`, `alpha_mode`, `emissive_exposure`, `mesh_colors`, `texture`, `texture_coordinates`, `texture_orm_packing`, `texture_resolution`, `texture_transform`, `usd_display_color`, `usd_material_subsets`, `usd_mesh_attributes`, `usd_shader`, `usd_texture`, `visual_proxy` | Appearance only; ignored for physics. Drops and bakes count for rendering; exact channel packing does not. A renderer can explicitly declare support for a feature it preserves on a verbatim native path. A USD filename alone does not imply MDL support. |
| Inertia, force and velocity limits, actuators and drives, passive joint dynamics, collision geometry/filtering/contact | Excluded from ranking when they would lose authored physics; allowed physical omissions and approximations report `approximated` on direct sources. Exact restores and equivalent mappings never count. They do not enter render ranking. |
| Missing bodies or joints, changed joint types, lost constraints/couplings/tendons or actuators, unknown loss features | Refused for physics unless the adapter actually preserves or restores the feature. Unknown loss features are refused for every role. |
| Canonical mismatch, missing/unreadable file, or failed conversion | Option ineligible, even if pinned or `Asset.load(strict=False)`. |

`world.build_report()` is the applied decision ledger, including refusals on failure.
`world.asset_report()` gives source details by consumer and entity, with
canonical/source file provenance, the target, reason, fallback details and the
options actually considered. `world.render_pipeline.output_metadata(...)`
includes the same source provenance in `asset_sources`. Use
`handle.provenance` for direct per-consumer use after selection; `handle.selections`
keeps separate decisions for requested targets. Renderer variants with identical
asset choices share a renderer build. Different choices use separate render
instances synchronized to the same physics state. `asset.export(...)` always
exports the canonical IR; it does not run backend source selection.

## Many assets at once

To see how an importer change affects hundreds of published assets, run the [asset corpus](asset-corpus.md); its report groups outcomes by stage and diagnostic code.

## Short labels for public ABO objects

Write `metadata.language_annotations` as two or three distinct instruction
labels: the exact `noun`, optionally a more specific everyday type, then a
visible description containing the noun or type. For example:
`["rug", "area rug", "grey and teal lattice rug"]`. Use one to eight lowercase
ASCII words per label. Hyphens and possessives are fine; omit quotes, trailing
punctuation, digits, dimensions, brands, model names and sales copy. Use the
singular unless the scan really shows a set.

Check every description against the catalogue still. Prefer the picture over
the listing and only name materials that are evident or documented. Record
`source = "visual-review"`, the review date (`reviewed`), and one sentence
about what you saw (`basis`) in `[metadata.language_provenance]`.
`unienv_sim_assets.abo_labels.lint_abo_labels(metadata)` checks the format
and common listing terms; it cannot replace the picture check.
