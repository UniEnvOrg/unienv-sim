# ABO B07VQSWN33: amazon brand - movian rotsee - divano a 3 posti, grigio chiaro

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 19 → 19 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 18.9599460 of 18.9599460 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vsslkp2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 19 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 9/11 patches, 11 hulls; skipped 12 without a hit and 30 with d>80 mm. Before {'missing': 12, 'short_cells': 14861, 'max_short_mm': 114.0485, 'phantom_cells': 173, 'max_phantom_mm': 17.2931}; after {'missing': 3, 'short_cells': 113, 'max_short_mm': 81.9329, 'phantom_cells': 173, 'max_phantom_mm': 17.2931}.

- #1 at [52, 163]: 448 cells, 155.254 cm³ deficit, accepted, 2 hulls.
- #2 at [53, 291]: 2338 cells, 470.378 cm³ deficit, accepted, 2 hulls.
- #3 at [55, 423]: 111 cells, 24.353 cm³ deficit, no 3x3, 0 hulls.
- #4 at [60, 176]: 4784 cells, 602.831 cm³ deficit, accepted, 1 hulls.
- #5 at [60, 312]: 2893 cells, 387.870 cm³ deficit, accepted, 1 hulls.
- #6 at [61, 58]: 1280 cells, 143.391 cm³ deficit, accepted, 1 hulls.
- #7 at [154, 454]: 95 cells, 14.245 cm³ deficit, accepted, 1 hulls.
- #8 at [158, 2]: 2364 cells, 354.591 cm³ deficit, accepted, 1 hulls.
- #9 at [171, 436]: 42 cells, 4.316 cm³ deficit, accepted, 1 hulls.
- #10 at [176, 169]: 475 cells, 212.581 cm³ deficit, accepted, 1 hulls.
- #11 at [180, 162]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 0 without a hit and 1 with d>80 mm. Before {'missing': 0, 'short_cells': 1498, 'max_short_mm': 87.093, 'phantom_cells': 2, 'max_phantom_mm': 4.7015}; after {'missing': 0, 'short_cells': 1498, 'max_short_mm': 87.093, 'phantom_cells': 2, 'max_phantom_mm': 4.7015}.

- #1 at [169, 96]: 1490 cells, 341.678 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [177, 158]: 3 cells, 0.556 cm³ deficit, no 3x3, 0 hulls.
- #3 at [182, 158]: 4 cells, 0.786 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 30 convex hulls including 11 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
