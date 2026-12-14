# ABO B075X33SQY: amazon brand – stone & beam charles classic oversized leather loveseat, charcoal

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 16 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 32 → 32 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 13.8984830 of 13.8984830 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x4t4bf`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 32 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/11 patches, 6 hulls; skipped 0 without a hit and 59 with d>80 mm. Before {'missing': 0, 'short_cells': 26718, 'max_short_mm': 259.7768, 'phantom_cells': 1, 'max_phantom_mm': 22.5766}; after {'missing': 0, 'short_cells': 19223, 'max_short_mm': 259.7768, 'phantom_cells': 1, 'max_phantom_mm': 22.5766}.

- #1 at [63, 48]: 19156 cells, 4300.523 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [63, 290]: 1 cells, 1.608 cm³ deficit, no 3x3, 0 hulls.
- #3 at [64, 291]: 1 cells, 1.710 cm³ deficit, no 3x3, 0 hulls.
- #4 at [65, 40]: 2219 cells, 495.238 cm³ deficit, accepted, 4 hulls.
- #5 at [68, 271]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #6 at [69, 62]: 2697 cells, 539.730 cm³ deficit, accepted, 1 hulls.
- #7 at [69, 194]: 2579 cells, 475.029 cm³ deficit, accepted, 1 hulls.
- #8 at [201, 41]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #9 at [201, 168]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #10 at [202, 43]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #11 at [202, 169]: 2 cells, 0.279 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 10 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 10317, 'max_short_mm': 75.3492, 'phantom_cells': 81, 'max_phantom_mm': 16.7423}; after {'missing': 1, 'short_cells': 7, 'max_short_mm': 12.546, 'phantom_cells': 81, 'max_phantom_mm': 16.7423}.

- #1 at [28, 123]: 10310 cells, 3644.702 cm³ deficit, accepted, 10 hulls.
- #2 at [300, 192]: 7 cells, 1.685 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 48 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
