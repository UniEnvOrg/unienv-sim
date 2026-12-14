# ABO B07PBZL4SK: charcoal leather ottoman with a box cushion

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

25 bounded convex pieces. Connected components subdivided by 17 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 25 → 25 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 2.6364852 of 2.6364852 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p7nw7cq`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 25 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/11 patches, 5 hulls; skipped 32 without a hit and 1 with d>80 mm. Before {'missing': 32, 'short_cells': 5332, 'max_short_mm': 257.3769, 'phantom_cells': 4, 'max_phantom_mm': 5.24}; after {'missing': 32, 'short_cells': 62, 'max_short_mm': 257.3769, 'phantom_cells': 4, 'max_phantom_mm': 5.24}.

- #1 at [38, 20]: 1316 cells, 192.494 cm³ deficit, accepted, 1 hulls.
- #2 at [38, 64]: 2667 cells, 423.549 cm³ deficit, accepted, 1 hulls.
- #3 at [57, 0]: 18 cells, 9.136 cm³ deficit, no 3x3, 0 hulls.
- #4 at [86, 2]: 5 cells, 1.249 cm³ deficit, no 3x3, 0 hulls.
- #5 at [86, 14]: 1042 cells, 132.195 cm³ deficit, accepted, 1 hulls.
- #6 at [120, 3]: 18 cells, 3.579 cm³ deficit, no 3x3, 0 hulls.
- #7 at [122, 110]: 1 cells, 0.481 cm³ deficit, no 3x3, 0 hulls.
- #8 at [129, 61]: 148 cells, 16.689 cm³ deficit, accepted, 1 hulls.
- #9 at [130, 31]: 97 cells, 10.507 cm³ deficit, accepted, 1 hulls.
- #10 at [143, 2]: 6 cells, 1.724 cm³ deficit, no 3x3, 0 hulls.
- #11 at [147, 89]: 13 cells, 1.772 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 30 convex hulls including 5 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
