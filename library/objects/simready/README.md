# SimReady rigid-object packages

The historical pilot packages were `objects/simready/dishware_bowl_a01@0.1.1` and `objects/simready/{box_cardboard_a01,dishware_mug_a01}@0.1.0`. The `_usd` specs below are historical intake used to reproduce the NVIDIA pins. The released `_glb` pilot specs are withdrawn, not alternative sources for the new packages.

With `unienv-sim[collider-fit,usd]`, run `python scripts/refit_colliders.py --source MATERIALIZED_SIMREADY --output REVIEW --sheet objects/simready/NAME` on local package trees including their pinned `simready_usd/` dependencies. It compares reduced hulls, undecimated CoACD cuts and round-vessel sectors against the surfaces a 3 mm probe can reach, through-openings and CPU settling. Recorded input simplifications require the exact tool versions in the recipe. The output contains JSON decisions, optional comparison images and three-file overrides in `pass/` or `review/`; apply neither without the normal export checks. No library file or lock is updated. The counts below describe those pilot versions, not later refits.

## Shared source and physics

All three packages select `asset.usda` for every backend. This small layer composes NVIDIA's original USD from `nvidia/simready-assets@dd1221ce6cb796f5a62dc6534bf9e902c995bfb2`, including its geometry, materials and authored datum. There is no GLB, copied upstream USD, MDL or texture in the archive. The layer disables collision on the upstream render mesh, applies explicit body-level mass/COM/inertia, and references the separate hash-locked `collision.usda` containing the convex pieces. Contact material bindings retain the upstream USD material. The native USD route keeps its bindings; the portable route imports their supported PBR inputs.

| Asset | Shared collision | Explicit mass and basis |
|---|---|---|
| Cardboard box | One 30-vertex convex hull replaces the upstream SDF. | **1 kg**, the upstream GLB baseline for an empty carton. The 0.18473 m³ enclosed volume times the upstream 689 kg/m³ is **127.3 kg** as a solid; the visible mesh does not represent the cardboard thickness. Keep the upstream USD collider COM and rescale its inertia from 0.999966 kg to exactly 1 kg. |
| Bowl | 28 CoACD hulls, at most 48 vertices each. | **0.260 kg** derived by UniEnv: 33.378 cm³ of watertight shell times the upstream 7800 kg/m³ gives 0.26035 kg. The 1 kg GLB baseline would imply roughly 30,000 kg/m³; the original portable 33 g was the 1000 kg/m³ fallback, not an upstream weighing. Integrate inertia from the same shell and use its axisymmetry. |
| Mug | 26 CoACD hulls, at most 48 vertices each. | **0.1 kg**, the upstream GLB baseline. 43.294 cm³ times the upstream 7800 kg/m³ gives **0.338 kg** for solid steel throughout the shell. The baseline implies 2310 kg/m³, plausible for a lightweight ceramic or metal mug; the material category alone is not a steel composition or a measured weight. Integrate inertia over the shell at 0.1 kg. |

The pinned USD does have mass opinions on instance-proxy **collider** meshes, not explicit properties on the rigid bodies. Put the effective parameters on the bodies rather than rely on each consumer's treatment of collider opinions and material density.

CoACD 1.0.14 runs offline with seed `20261209`; the exact options are in the package attribution. For the bowl the 28-piece limit raised CoACD's reported normalized concavity from the requested `0.07` to `0.08646`. A centred vertical query hit the bowl cavity floor at approximately 5.3 mm versus 3.2 mm on the original surface; for the mug it hit at 4.9 mm versus 5.9 mm above the original datum. The pieces preserve both cavity openings but are not an exact SDF/surface substitute.

For the box, the fitted hull's sampled source-to-collider mean/p95/max distances are **0.43/1.65/5.47 mm**; collider-to-source are **0.41/1.62/4.95 mm**. For comparison, the uncapped 137-vertex convex hull had 0.20/0.74/5.52 mm and 0.19/0.68/4.99 mm, and the axis-aligned box's sampled maximum was 9.61 mm in the worse direction. Each direction used all source-side vertices plus 25,000 area-weighted triangle samples; these are sampled surface distances, not global Hausdorff bounds. The fitted hull is a single GPU-compatible convex piece and does not change the datum.

### Offline UDIM intake

For tiled SimReady materials, run `udim_atlas.build(source, entry, dest)`
**before** adding the physics wrapper. `source` must be a complete local tree
with all matching tiles verified against the pinned upstream inventory and all
USD paths screened for containment. `entry` is the package-relative root USD;
`dest` must not exist. The converter never downloads files or modifies the
source. It requires USD, NumPy, OpenCV and Pillow.

- Use the returned `entry` (`udim.usdc`) as the visual sublayer of `asset.usda`.
  Its face-varying UV overrides select padded cells by face centroid; faces
  straddling a seam or touching an entirely missing tile raise `Hold`.
- Package the returned `modified` paths as hashed intake files, **not** Git
  blobs. Include the returned `attribution` text and modified-file list in
  the recipe. Source layers with tiled shader inputs are replaced at the same
  relative paths so neither Preview nor MDL contains unresolved UDIM patterns.
  Resolve the remaining dependency closure from the original pins as usual.
- The 8K limit applies to the longest side. Channels share one grid per
  material. Smaller or rectangular tiles are resampled into the same square
  cells; ordinary textures in a tiled material repeat in each cell. This does
  not alter bindings or UVs on faces with ordinary materials.
- Discard partial output on failure. Compare an atlas preview with the native
  UDIM source before staging. The usual physics and publication checks still
  apply.

### Mass review

Model sealed retail goods full and open or reusable containers empty. A
published weight for that product in that state wins over estimates. Net
contents alone exclude the package.

For reviewed single-body USD and MJCF recipes, preview changes with
`python scripts/revise_masses.py --table review.csv --library library --packages RESOLVED`.
The CSV columns are `id,digest,link,mass_kg,inertia,basis`. Use the reviewed
parent digest, link name or USD path, and a sentence explaining the estimate
or weighing. `scale` preserves the COM and principal axes; `solid` integrates
uniform density over the union of the collision pieces. The `overlap` column
is the fraction of summed volume removed by that union. `RESOLVED` contains
complete local `<id>/<version>` directories, including upstream files. Repeat
`--refit ID` for collision-only overrides in the recipe. Inspect the adjacent
`review.report.csv` before adding `--write`; only an entirely valid table is
applied. Stage and check the version bump separately.

`mass_policy.py` checks kg and metre-scale home collision bounds regardless of
whether the mass is authored or estimated. `build_collision.py` runs the gate
before writing the rigid override. For articulated intake, call
`mass_policy.gate(package)` after fixed merges, with one `Link` per surviving
body (sum of its convex-piece volumes, in m³), the real package name,
all collision material binding basenames and the mass selection basis.
W± (class interval), B+ (link density), V (large bounding-volume fallback)
and S (oversize object) block intake. D± (total hull density) warn only.

`check(package)` returns the flags. `correct(package)` returns new mass
properties, or `None` if the rule does not justify a change. Supply the
original diagonal moments, axes and COM; for redistribution include the
body-local hulls and summed volume × bound density per link. Only supply a
shell mesh after checking both walls in section. A closed wrapping around
contents is not itself a shell measurement. Record explicit contents once.

For B+ without a class prior, only explicitly reviewed IDs may use a
split-only correction (retain total) or the solid rule (sum hull volume ×
bound density for compact material parts). Both recompute solid inertia.
All corrections floor links at 2 g for stability, paid by the heaviest
link; this floor is exempt from B+ only, not the package density checks.
Reviewed folded-carton bundles use counted blanks and straps, with a ±30%
band, instead of the single-carton envelope interval.

`revise(directory, source_tree, row, review)` previews a 0.1.0 mass-audit CSV
row against the original package and pinned external files. The review is a
dict: `both_walls` for a confirmed shell; `content_site` and `container_part`
for a separately weighed filling and wrapper; `liquid_component_faces` and
`liquid_density` for a reviewed, uniquely identifiable liquid component
inside a combined mesh. Use `write=True` only for reviewed rows. Then stage
as usual to regenerate the lock. No source-tree or temporary intake scripts
are imported.

### Support fit for free objects

`build_collision.py` applies `unienv_sim.assets.support_foot` after fitting
and computing mass from the source, **not** when loading an existing asset.
Fixed objects bypass it. The visual, mass, COM, inertia, frame, contact
parameters and materials are unchanged. The `support_foot` receipt gives
metre values and zero-based hull indices; the resume key includes the fitter.

* Starting at the lowest visual vertex `z0`, use a 0.25 mm support band.
  Independently find the lowest collider vertex level `zr` whose band spans
  at least three quadrants about the physical COM. Raise lower tips to `zr`.
  If `zr` is more than 0.05 mm above `z0`, lower just the band to align it.
  Clamp every vertex to at least `z0`, including sub-tolerance negatives.
  A stray low visual vertex can pull `z0` down: it is the absolute minimum,
  not a percentile. To bound the correction, a raise or shift over
  max(3 mm, 1% visual height) is a hold, not a refit.
* With fewer than three contributing hulls, replace asymmetric sets of more
  than four sites **per hull** with four coplanar corners at `z0`. Use the
  largest inscribed rectangle centred on the band polygon's area centroid
  and aligned to its principal axes. When the principal moments are within
  1.25×, use the largest centred square over all orientations. Do not bridge
  separate hulls or fill a recessed base. Distributed feet (three or more
  hulls) keep their individual sites after levelling.
* Require the COM projection to be inside the final support polygon by at
  least max(2 mm, 10% of its inradius). An unsuccessful fit returns the
  original hulls and a reason; the builder records `support_review` and
  writes no candidate. Retain the receipt even for a hold.

For other free-object recipes such as ABO sector-v1.1, call the same helper
on convex `trimesh` pieces **after** the sector fit and **before** OBJ
serialization. Supply the upright visual and physical COM in the same
metre, Z-up frame as the hulls. Store the report in `DERIVATION`:

```python
from unienv_sim.assets.support_foot import balance_support_foot

candidate, report = balance_support_foot(pieces, visual, com)
derivation["support_foot"] = report
if not report["ok"]:
    raise ValueError(report["reason"])  # hold for review
```

For a reviewed object with **measured** late creep (over 10 µm on any
OvPhysX row from 15 to 20 s), opt in with `mode="sole"` and supply
`base_thickness_m` if the visual base is thinner than 5 mm. Pass only the
base link's pieces and visual, with the whole object's home COM. If the
projected visual band fills ≥90% of its convex hull, the last output piece
is a single prism over that footprint, 1–5 mm thick. Intersect overlapping
pieces with the half-space above it, keeping the side walls unchanged there.
A separate piece still reaching the band is a hold. A low fill falls back
to ordinary balancing (`sole_skipped`). Record the sole area, thickness and
raised vertex count in `DERIVATION`. Keep the existing link inertials, never
repeat volume-based mass attribution. Review a before/after sheet and run
G8 for the version bump; don't apply this to the whole collection.

Use a separate `--output` for review. The builder refuses to overwrite an
existing in-repository recipe. A successful fit is **not** approval: rerun
all existing depth, clearance, support, pose/settle and package checks on
the serialized candidate. For a live recipe keep the original on any hold
or regression and record the attempted change as a no-op fallback in the
review receipt. New or previously held objects remain held on failure.
Check the geometric visual datum (≤0.1 mm sink) separately from soft-contact
compliance in the dynamic checks. Do not move the visual to pass a gate.

### Build and validate

For new source assets, prepare an audited `--intake` and build the collision
layers into a separate output directory. For existing recipes, stage and
verify from the repository root, for example:

```sh
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 python library/objects/simready/build_collision.py \
  --intake "$AUDITED_INTAKE" --receipts "$RECEIPTS" --output "$GENERATED_LIBRARY"
unienv-sim-assets stage --out "$STAGED" objects/simready/box_cardboard_a01
unienv-sim-assets verify "$STAGED" --backends release --ovrtx-store "$RENDER_STORE"
```

The worker takes an audited `--intake` JSON list of rows with `id`, `tier`, `source_tree`, `source`, `source_spec`, `source_lock`, `fit`, `mass_model`, `mass_kg` and `mass_basis`. The template supplies the original exact USD dependency paths and grants; the worker checks the upstream hashes and closed dependency graph, emits only the two local USD layers and a spec, and writes a per-package `built` or `skipped` receipt. A resume reuses a receipt only when recipe/tool inputs and generated byte hashes still match. Multiple bodies, articulation, unsuitable frames/geometry, unresolved dependencies, or unaudited mass/rights stay in review rather than becoming guessed assets.

The release profile checks full MuJoCo loaded parity and OvPhysX's five-step native rest profile. The broader OvPhysX diagnostics cannot read cooked hull geometry or per-pair filter state from PhysX's tensor API. A separate drop into each free vessel on a floor verifies functional cavity contact in both backends. G13 is advisory at `0.x`. The original bowl (`0.1.0`) lacked a stable support polygon. The collider-only `0.1.1` patch passes the canonical frame check: the collision foot starts 0.872 mm above the authored base, with seven support points and the projected COM 29.010 mm inside the support polygon in the authored +Z pose. The visual and frame did not move. The mug retains its nonstandard upstream datum.

The release dry-run requires a digest-matched `isaaclab-newton.ovrtx` still for each package. After binding those stills with `verify --ovrtx-store`, use `publish --dry-run` against the live head; do not publish until approved.

## Historical A9 USD / GLB pilots

Three model pairs, all `0.1.0`. The USD and GLB are separate packages, not
interchangeable backend variants: their collision shapes and mass properties
are independently authored and checked. These are external-only packages;
archives contain only generated `package.json` and `manifest.json`. No upstream
assets, shaders, or textures are vendored or republished.

The USD sources are NVIDIA SimReady's [public dataset][usd] at
`dd1221ce6cb796f5a62dc6534bf9e902c995bfb2`. The portable [codepawl GLB
conversions][glb] are at `d529a9403ea062d57b3c0c5d7c01473b0db0beef`. Each
package pins upstream files individually and links the original CC BY 4.0
notice. GLB packages also pin the converter's credit. The USD's referenced
OmniPBR modules carry their own BSD-3-Clause notices. The portable importer
reads authored USD shader inputs (not MDL code); GLB keeps its embedded PBR
bindings. All six were read back with their upstream base-colour,
metallic-roughness and normal maps intact.

## Physics and frames

GLB physics import supports a single dynamic body. It maps the authored mass,
centre of mass and principal inertia to the project's Z-up frame. Packed
SimReady hulls take precedence over the fallback KHR mesh collider; an absent
inertia tensor is integrated from the hulls at the authored mass. Collision
materials use the portable friction/restitution representation. Multi-body or
articulated files, kinematic bodies, standalone shape libraries and unequal
static/dynamic friction are refused rather than loaded with visual-only
physics. Unknown extensions (including legacy `OMI_collider`) are refused
unless they are on the known non-physics list. Ordinary glTF without physics
data and with only supported extensions still uses the visual-mesh fallback.

`front` on a rigid object is a declaration for human review, not an inferred
orientation. No asset was reoriented or re-centred to pass the gate.

Run loaded parity against each package manifest, not every USD file inside
its staged tree: upstream payload layers and runner scenes are not the
package's selected source. The historical `_usd` and `_glb` pilot recipes
are not the current prepared rigid-object packages.

[usd]: https://huggingface.co/datasets/nvidia/simready-assets
[glb]: https://huggingface.co/datasets/codepawl/simready-glb

### Articulated intake sizing

The articulated batch inspector uses `articulation_intake.body_budget_issue`
with the composed rigid-body count before contracting fixed groups or fitting
colliders. The 128-body resource cap replaces the 32-body pilot cap; it does
not relax joint, collider, or backend parity checks.

The articulated collider budget retains the usual 28-piece frame allowance
and adds one slot per independent moving body after fixed groups are
contracted. It still requires coverage of each exposed source part within its
own rigid group. Fixed-only intake and the per-hull vertex limit are unchanged.

### Passive joint dynamics

After mass review, compute `plan = joint_policy.compute(ir, package_id,
retained_passive_springs)` from the composed home pose, not the original
unmerged bodies. Pass the joint names of any original passive springs.
Each scalar joint uses its entire child subtree. The free scene base is not
an internal joint. `joint_policy.author(layer, ir, plan)` writes only the
joint dynamics on the existing metre-scale override layer. It requires
passive damping or passive spring tags; it does not convert source servos.
Only `held` joints get the `unienvSimFrictionHold` custom-data flag. It asks
soft dry-friction solvers to resist creep, without raising breakaway effort.
For these joints also compare drift from home under gravity, base fixed,
contacts off, after 1 and 10 seconds. Record the backend and timestep.
Record `joint_policy.POLICY` in `attribution.physics.joint_policy`. For an
existing package, `joint_policy.revise(directory, tree)` applies this to the
matching staged tree and increments the patch. Restage to regenerate the lock.

Run both MuJoCo and OvPhysX. Settle on the floor with a free base for 1 s;
use `Dynamics.hold_ok` on maximum absolute departures from home and from
the start of the following 1 s hold. For a separate trial per joint, weld
the base, disable gravity and contact, and use `Dynamics.trial(joint)` for
the signed effort and minimum travel. Drive for 0.5 s toward the longer
range. `Dynamics.drive_ok` takes travel in that direction, absolute home
error and speed 1 s after release, and maximum absolute departure over the
next 0.5 s. Report retained-spring exceptions rather than replacing the
source springs. All inputs are in SI, including radians for hinges.
