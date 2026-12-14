# ABO B07DBHGHRV: blue armchair with rolled arms

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 40 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 2.8826068 of 2.8867086 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07dbdv64g`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/17 patches, 5 hulls; skipped 1 without a hit and 1 with d>80 mm. Before {'missing': 1, 'short_cells': 3162, 'max_short_mm': 83.7133, 'phantom_cells': 962, 'max_phantom_mm': 180.5073}; after {'missing': 1, 'short_cells': 79, 'max_short_mm': 83.7133, 'phantom_cells': 962, 'max_phantom_mm': 180.5073}.

- #1 at [49, 68]: 526 cells, 60.597 cm³ deficit, accepted, 1 hulls.
- #2 at [50, 29]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #3 at [50, 124]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #4 at [51, 125]: 3 cells, 0.467 cm³ deficit, no 3x3, 0 hulls.
- #5 at [53, 28]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #6 at [63, 126]: 2 cells, 0.271 cm³ deficit, no 3x3, 0 hulls.
- #7 at [64, 45]: 1586 cells, 200.588 cm³ deficit, accepted, 1 hulls.
- #8 at [66, 27]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #9 at [102, 83]: 254 cells, 26.625 cm³ deficit, accepted, 1 hulls.
- #10 at [116, 8]: 21 cells, 10.001 cm³ deficit, no 3x3, 0 hulls.
- #11 at [116, 136]: 24 cells, 11.834 cm³ deficit, no 3x3, 0 hulls.
- #12 at [124, 8]: 2 cells, 2.312 cm³ deficit, no 3x3, 0 hulls.
- #13 at [124, 144]: 28 cells, 4.081 cm³ deficit, accepted, 1 hulls.
- #14 at [129, 7]: 1 cells, 0.909 cm³ deficit, no 3x3, 0 hulls.
- #15 at [138, 21]: 689 cells, 134.607 cm³ deficit, accepted, 1 hulls.
- #16 at [141, 7]: 17 cells, 3.618 cm³ deficit, no 3x3, 0 hulls.
- #17 at [142, 146]: 4 cells, 0.457 cm³ deficit, no 3x3, 0 hulls.
back: 5/9 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 478, 'max_short_mm': 9.998, 'phantom_cells': 3141, 'max_phantom_mm': 35.4698}; after {'missing': 0, 'short_cells': 30, 'max_short_mm': 6.8699, 'phantom_cells': 3141, 'max_phantom_mm': 35.4698}.

- #1 at [7, 154]: 21 cells, 2.661 cm³ deficit, no 3x3, 0 hulls.
- #2 at [15, 156]: 48 cells, 5.481 cm³ deficit, accepted, 1 hulls.
- #3 at [16, 165]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #4 at [57, 170]: 18 cells, 2.076 cm³ deficit, accepted, 1 hulls.
- #5 at [62, 134]: 6 cells, 0.627 cm³ deficit, no 3x3, 0 hulls.
- #6 at [62, 157]: 248 cells, 32.358 cm³ deficit, accepted, 1 hulls.
- #7 at [71, 169]: 91 cells, 11.759 cm³ deficit, accepted, 1 hulls.
- #8 at [140, 164]: 2 cells, 0.234 cm³ deficit, no 3x3, 0 hulls.
- #9 at [141, 153]: 43 cells, 7.374 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 58 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
