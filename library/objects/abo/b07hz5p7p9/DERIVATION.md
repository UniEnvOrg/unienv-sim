# ABO B07HZ5P7P9: amazon brand – stone & beam bagley sectional component, left-facing loveseat, fabric, linen

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 12.5915682 of 12.5922309 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hz7pg4d`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/16 patches, 7 hulls; skipped 9 without a hit and 63 with d>80 mm. Before {'missing': 9, 'short_cells': 18557, 'max_short_mm': 159.5162, 'phantom_cells': 0, 'max_phantom_mm': 2.6601}; after {'missing': 9, 'short_cells': 61, 'max_short_mm': 159.5162, 'phantom_cells': 3, 'max_phantom_mm': 4.1118}.

- #1 at [67, 155]: 1 cells, 0.995 cm³ deficit, no 3x3, 0 hulls.
- #2 at [70, 120]: 3223 cells, 810.898 cm³ deficit, accepted, 3 hulls.
- #3 at [70, 156]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #4 at [70, 164]: 10423 cells, 2112.263 cm³ deficit, accepted, 1 hulls.
- #5 at [74, 108]: 133 cells, 21.747 cm³ deficit, accepted, 1 hulls.
- #6 at [84, 115]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #7 at [85, 116]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #8 at [86, 113]: 1 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #9 at [88, 116]: 2 cells, 0.314 cm³ deficit, no 3x3, 0 hulls.
- #10 at [91, 115]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #11 at [111, 38]: 4558 cells, 983.115 cm³ deficit, accepted, 1 hulls.
- #12 at [130, 34]: 140 cells, 24.271 cm³ deficit, accepted, 1 hulls.
- #13 at [182, 154]: 2 cells, 0.264 cm³ deficit, no 3x3, 0 hulls.
- #14 at [192, 150]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #15 at [193, 159]: 3 cells, 1.234 cm³ deficit, no 3x3, 0 hulls.
- #16 at [194, 46]: 3 cells, 0.469 cm³ deficit, no 3x3, 0 hulls.
back: 1/4 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4298, 'max_short_mm': 29.0772, 'phantom_cells': 0, 'max_phantom_mm': 1.9831}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.7553, 'phantom_cells': 0, 'max_phantom_mm': 3.6474}.

- #1 at [33, 145]: 4292 cells, 1414.053 cm³ deficit, accepted, 4 hulls.
- #2 at [72, 186]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [78, 187]: 3 cells, 0.319 cm³ deficit, no 3x3, 0 hulls.
- #4 at [85, 188]: 2 cells, 0.231 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 59 convex hulls including 11 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy chair label corrected: the scan and listing show a sofa. No change to scan size.
