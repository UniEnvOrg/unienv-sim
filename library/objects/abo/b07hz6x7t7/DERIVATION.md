# ABO B07HZ6X7T7: amazon brand – stone & beam bagley sectional component, right-facing corner sofa, fabric, stone

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 21.0063792 of 21.0070419 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hz1p1hr`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/19 patches, 9 hulls; skipped 11 without a hit and 130 with d>80 mm. Before {'missing': 11, 'short_cells': 32106, 'max_short_mm': 262.501, 'phantom_cells': 10, 'max_phantom_mm': 201.8354}; after {'missing': 11, 'short_cells': 15442, 'max_short_mm': 262.501, 'phantom_cells': 79, 'max_phantom_mm': 201.8354}.

- #1 at [74, 303]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 202]: 15452 cells, 3516.323 cm³ deficit, remaining budget, 0 hulls.
- #3 at [75, 71]: 9032 cells, 2188.065 cm³ deficit, accepted, 5 hulls.
- #4 at [75, 182]: 7117 cells, 1340.170 cm³ deficit, accepted, 1 hulls.
- #5 at [75, 187]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #6 at [75, 291]: 3 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.
- #7 at [75, 298]: 5 cells, 0.561 cm³ deficit, no 3x3, 0 hulls.
- #8 at [76, 188]: 4 cells, 0.524 cm³ deficit, no 3x3, 0 hulls.
- #9 at [77, 192]: 36 cells, 3.933 cm³ deficit, accepted, 1 hulls.
- #10 at [77, 327]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #11 at [78, 334]: 165 cells, 29.028 cm³ deficit, accepted, 1 hulls.
- #12 at [90, 141]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #13 at [95, 345]: 1 cells, 0.137 cm³ deficit, no 3x3, 0 hulls.
- #14 at [97, 346]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #15 at [108, 363]: 143 cells, 18.779 cm³ deficit, accepted, 1 hulls.
- #16 at [121, 429]: 1 cells, 1.903 cm³ deficit, no 3x3, 0 hulls.
- #17 at [194, 310]: 9 cells, 1.514 cm³ deficit, no 3x3, 0 hulls.
- #18 at [201, 308]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #19 at [205, 424]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
back: 1/4 patches, 2 hulls; skipped 0 without a hit and 6 with d>80 mm. Before {'missing': 0, 'short_cells': 9124, 'max_short_mm': 119.0314, 'phantom_cells': 108, 'max_phantom_mm': 359.7871}; after {'missing': 0, 'short_cells': 7347, 'max_short_mm': 119.0314, 'phantom_cells': 108, 'max_phantom_mm': 359.7871}.

- #1 at [69, 147]: 1777 cells, 660.152 cm³ deficit, accepted, 2 hulls.
- #2 at [148, 189]: 14 cells, 2.133 cm³ deficit, no 3x3, 0 hulls.
- #3 at [173, 121]: 7326 cells, 2789.558 cm³ deficit, remaining budget, 0 hulls.
- #4 at [174, 187]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 59 convex hulls including 11 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
