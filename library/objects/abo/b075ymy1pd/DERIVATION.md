# ABO B075YMY1PD: light grey stool with arms and a back cutout

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

46 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 46 → 46 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 2.0314221 of 2.0314221 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075ymn19p`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 46 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/7 patches, 5 hulls; skipped 70 without a hit and 1 with d>80 mm. Before {'missing': 70, 'short_cells': 1793, 'max_short_mm': 575.042, 'phantom_cells': 2, 'max_phantom_mm': 222.4956}; after {'missing': 70, 'short_cells': 25, 'max_short_mm': 575.042, 'phantom_cells': 2, 'max_phantom_mm': 222.4956}.

- #1 at [28, 38]: 754 cells, 104.439 cm³ deficit, accepted, 1 hulls.
- #2 at [41, 81]: 321 cells, 56.770 cm³ deficit, accepted, 2 hulls.
- #3 at [42, 19]: 7 cells, 0.907 cm³ deficit, no 3x3, 0 hulls.
- #4 at [49, 18]: 4 cells, 0.553 cm³ deficit, no 3x3, 0 hulls.
- #5 at [56, 10]: 129 cells, 20.792 cm³ deficit, accepted, 1 hulls.
- #6 at [99, 25]: 564 cells, 96.162 cm³ deficit, accepted, 1 hulls.
- #7 at [108, 13]: 13 cells, 1.405 cm³ deficit, no 3x3, 0 hulls.
back: 0/8 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 29, 'max_short_mm': 10.0944, 'phantom_cells': 678, 'max_phantom_mm': 42.549}; after {'missing': 0, 'short_cells': 29, 'max_short_mm': 10.0944, 'phantom_cells': 678, 'max_phantom_mm': 42.549}.

- #1 at [26, 199]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #2 at [31, 201]: 3 cells, 0.384 cm³ deficit, no 3x3, 0 hulls.
- #3 at [44, 198]: 6 cells, 0.693 cm³ deficit, no 3x3, 0 hulls.
- #4 at [77, 201]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.
- #5 at [83, 175]: 8 cells, 1.065 cm³ deficit, no 3x3, 0 hulls.
- #6 at [92, 198]: 2 cells, 0.368 cm³ deficit, no 3x3, 0 hulls.
- #7 at [95, 189]: 2 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #8 at [95, 194]: 6 cells, 1.031 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 51 convex hulls including 5 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
