# ABO B082VLYF5W: amazon brand – stone & beam westview extra-deep down-filled sofa couch, cream

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

29 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 29 → 29 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 16.5384586 of 16.5384586 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b082vl45z5`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 29 unchanged existing pieces + 2 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/17 patches, 1 hulls; skipped 0 without a hit and 116 with d>80 mm. Before {'missing': 0, 'short_cells': 39122, 'max_short_mm': 260.3354, 'phantom_cells': 61, 'max_phantom_mm': 8.2655}; after {'missing': 0, 'short_cells': 39092, 'max_short_mm': 260.3354, 'phantom_cells': 61, 'max_phantom_mm': 8.2655}.

- #1 at [71, 40]: 2 cells, 2.308 cm³ deficit, no 3x3, 0 hulls.
- #2 at [72, 42]: 1 cells, 1.563 cm³ deficit, no 3x3, 0 hulls.
- #3 at [74, 42]: 38859 cells, 8721.436 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [76, 232]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #5 at [77, 233]: 2 cells, 0.245 cm³ deficit, no 3x3, 0 hulls.
- #6 at [80, 229]: 8 cells, 0.831 cm³ deficit, no 3x3, 0 hulls.
- #7 at [80, 399]: 3 cells, 0.351 cm³ deficit, no 3x3, 0 hulls.
- #8 at [82, 243]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #9 at [82, 245]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #10 at [114, 232]: 5 cells, 0.506 cm³ deficit, no 3x3, 0 hulls.
- #11 at [204, 229]: 30 cells, 9.202 cm³ deficit, accepted, 1 hulls.
- #12 at [204, 247]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #13 at [207, 117]: 38 cells, 8.932 cm³ deficit, no 3x3, 0 hulls.
- #14 at [208, 253]: 21 cells, 8.383 cm³ deficit, no 3x3, 0 hulls.
- #15 at [208, 309]: 27 cells, 3.883 cm³ deficit, no 3x3, 0 hulls.
- #16 at [209, 107]: 1 cells, 0.178 cm³ deficit, no 3x3, 0 hulls.
- #17 at [209, 345]: 5 cells, 1.303 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 488, 'max_short_mm': 44.1964, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 1, 'short_cells': 0, 'max_short_mm': 3.5952, 'phantom_cells': 0, 'max_phantom_mm': 2.419}.

- #1 at [311, 133]: 488 cells, 150.613 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 31 convex hulls including 2 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
