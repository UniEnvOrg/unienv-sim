# ABO B07HZ72KXX: amazon brand – stone & beam bagley sectional component, armless sofa, fabric, stone

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 15.9740401 of 15.9751820 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hz1l37b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/21 patches, 15 hulls; skipped 0 without a hit and 109 with d>80 mm. Before {'missing': 0, 'short_cells': 37261, 'max_short_mm': 292.4502, 'phantom_cells': 0, 'max_phantom_mm': 3.0183}; after {'missing': 0, 'short_cells': 5551, 'max_short_mm': 292.4502, 'phantom_cells': 55, 'max_phantom_mm': 6.0645}.

- #1 at [67, 264]: 1 cells, 0.485 cm³ deficit, no 3x3, 0 hulls.
- #2 at [68, 133]: 1 cells, 0.281 cm³ deficit, no 3x3, 0 hulls.
- #3 at [69, 132]: 1 cells, 0.310 cm³ deficit, no 3x3, 0 hulls.
- #4 at [69, 264]: 13554 cells, 3106.906 cm³ deficit, accepted, 6 hulls.
- #5 at [72, 264]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #6 at [72, 267]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #7 at [73, 158]: 5421 cells, 1312.618 cm³ deficit, remaining budget, 0 hulls.
- #8 at [74, 30]: 12766 cells, 2815.330 cm³ deficit, accepted, 8 hulls.
- #9 at [74, 264]: 41 cells, 5.266 cm³ deficit, no 3x3, 0 hulls.
- #10 at [75, 4]: 5320 cells, 1189.908 cm³ deficit, accepted, 1 hulls.
- #11 at [78, 151]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #12 at [141, 134]: 26 cells, 21.387 cm³ deficit, no 3x3, 0 hulls.
- #13 at [189, 387]: 7 cells, 3.778 cm³ deficit, no 3x3, 0 hulls.
- #14 at [191, 263]: 3 cells, 0.483 cm³ deficit, no 3x3, 0 hulls.
- #15 at [195, 134]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #16 at [199, 135]: 1 cells, 0.230 cm³ deficit, no 3x3, 0 hulls.
- #17 at [199, 139]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #18 at [199, 386]: 1 cells, 0.159 cm³ deficit, no 3x3, 0 hulls.
- #19 at [200, 384]: 1 cells, 1.323 cm³ deficit, no 3x3, 0 hulls.
- #20 at [201, 141]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #21 at [202, 246]: 1 cells, 1.563 cm³ deficit, no 3x3, 0 hulls.
back: 1/7 patches, 1 hulls; skipped 1 without a hit and 6 with d>80 mm. Before {'missing': 1, 'short_cells': 13860, 'max_short_mm': 130.7374, 'phantom_cells': 2, 'max_phantom_mm': 6.4899}; after {'missing': 1, 'short_cells': 9326, 'max_short_mm': 130.7374, 'phantom_cells': 2, 'max_phantom_mm': 6.4899}.

- #1 at [3, 129]: 4702 cells, 2075.315 cm³ deficit, remaining budget, 0 hulls.
- #2 at [132, 138]: 4 cells, 0.558 cm³ deficit, no 3x3, 0 hulls.
- #3 at [135, 129]: 4534 cells, 1962.837 cm³ deficit, accepted, 1 hulls.
- #4 at [261, 154]: 31 cells, 4.642 cm³ deficit, no 3x3, 0 hulls.
- #5 at [263, 122]: 4559 cells, 1763.572 cm³ deficit, remaining budget, 0 hulls.
- #6 at [263, 155]: 20 cells, 2.852 cm³ deficit, no 3x3, 0 hulls.
- #7 at [389, 122]: 4 cells, 0.460 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
