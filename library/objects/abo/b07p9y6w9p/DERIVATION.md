# ABO B07P9Y6W9P: amazon brand – rivet andrews contemporary top-grain leather sofa with removable cushions, black

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 44 → 44 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 15.8039655 of 15.8039660 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p8sthzg`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 44 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/12 patches, 4 hulls; skipped 0 without a hit and 150 with d>80 mm. Before {'missing': 0, 'short_cells': 31999, 'max_short_mm': 290.8934, 'phantom_cells': 11, 'max_phantom_mm': 4.9632}; after {'missing': 0, 'short_cells': 29533, 'max_short_mm': 290.8934, 'phantom_cells': 11, 'max_phantom_mm': 4.9632}.

- #1 at [47, 5]: 1081 cells, 195.427 cm³ deficit, accepted, 1 hulls.
- #2 at [47, 387]: 1037 cells, 165.411 cm³ deficit, accepted, 1 hulls.
- #3 at [47, 404]: 185 cells, 19.988 cm³ deficit, accepted, 1 hulls.
- #4 at [61, 30]: 12 cells, 7.745 cm³ deficit, no 3x3, 0 hulls.
- #5 at [61, 383]: 3 cells, 0.835 cm³ deficit, no 3x3, 0 hulls.
- #6 at [72, 31]: 29341 cells, 8334.886 cm³ deficit, budget, 0 hulls.
- #7 at [73, 38]: 1 cells, 0.186 cm³ deficit, no 3x3, 0 hulls.
- #8 at [138, 24]: 162 cells, 20.957 cm³ deficit, accepted, 1 hulls.
- #9 at [153, 208]: 3 cells, 0.351 cm³ deficit, no 3x3, 0 hulls.
- #10 at [157, 209]: 22 cells, 2.821 cm³ deficit, no 3x3, 0 hulls.
- #11 at [181, 35]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #12 at [181, 402]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1889, 'max_short_mm': 29.7068, 'phantom_cells': 0, 'max_phantom_mm': 0.0911}; after {'missing': 0, 'short_cells': 2, 'max_short_mm': 6.0342, 'phantom_cells': 0, 'max_phantom_mm': 3.1497}.

- #1 at [34, 141]: 1886 cells, 749.962 cm³ deficit, accepted, 2 hulls.
- #2 at [67, 176]: 1 cells, 0.594 cm³ deficit, no 3x3, 0 hulls.
- #3 at [197, 178]: 2 cells, 0.282 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 50 convex hulls including 6 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
