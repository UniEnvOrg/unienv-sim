# ABO B0853L1BMK: amazon brand – rivet eli modern curved-back barstool, graphite

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

34 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 34 → 34 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.5085926 of 1.5087404 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0853l9g5z`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 34 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/8 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2632, 'max_short_mm': 34.746, 'phantom_cells': 0, 'max_phantom_mm': 0.244}; after {'missing': 0, 'short_cells': 3, 'max_short_mm': 5.9618, 'phantom_cells': 0, 'max_phantom_mm': 1.2381}.

- #1 at [34, 7]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #2 at [35, 3]: 54 cells, 20.633 cm³ deficit, accepted, 1 hulls.
- #3 at [35, 76]: 739 cells, 112.085 cm³ deficit, accepted, 1 hulls.
- #4 at [40, 43]: 667 cells, 83.751 cm³ deficit, accepted, 1 hulls.
- #5 at [47, 1]: 471 cells, 65.164 cm³ deficit, accepted, 1 hulls.
- #6 at [66, 17]: 71 cells, 7.379 cm³ deficit, accepted, 1 hulls.
- #7 at [98, 14]: 627 cells, 89.094 cm³ deficit, accepted, 1 hulls.
- #8 at [111, 4]: 2 cells, 0.273 cm³ deficit, no 3x3, 0 hulls.
back: 6/7 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 252, 'max_short_mm': 34.3458, 'phantom_cells': 298, 'max_phantom_mm': 8.4461}; after {'missing': 0, 'short_cells': 6, 'max_short_mm': 11.147, 'phantom_cells': 298, 'max_phantom_mm': 8.4461}.

- #1 at [3, 203]: 35 cells, 11.936 cm³ deficit, accepted, 1 hulls.
- #2 at [5, 157]: 14 cells, 1.516 cm³ deficit, accepted, 1 hulls.
- #3 at [12, 181]: 58 cells, 9.621 cm³ deficit, accepted, 1 hulls.
- #4 at [73, 194]: 44 cells, 6.905 cm³ deficit, accepted, 1 hulls.
- #5 at [78, 207]: 6 cells, 1.146 cm³ deficit, no 3x3, 0 hulls.
- #6 at [82, 195]: 84 cells, 14.980 cm³ deficit, accepted, 1 hulls.
- #7 at [88, 157]: 11 cells, 1.184 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 46 convex hulls including 12 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
