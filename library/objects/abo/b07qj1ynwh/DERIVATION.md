# ABO B07QJ1YNWH: off-white dining chair with vertical channels

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

46 bounded convex pieces. Connected components subdivided by 3 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 46 → 46 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.6376510 of 1.6964634 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qgwnltv`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 46 unchanged existing pieces + 18 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/14 patches, 8 hulls; skipped 13 without a hit and 4 with d>80 mm. Before {'missing': 13, 'short_cells': 2727, 'max_short_mm': 89.5894, 'phantom_cells': 934, 'max_phantom_mm': 36.7482}; after {'missing': 13, 'short_cells': 87, 'max_short_mm': 89.5894, 'phantom_cells': 969, 'max_phantom_mm': 36.7482}.

- #1 at [41, 60]: 3 cells, 0.494 cm³ deficit, no 3x3, 0 hulls.
- #2 at [41, 81]: 3 cells, 0.426 cm³ deficit, no 3x3, 0 hulls.
- #3 at [41, 95]: 2 cells, 0.380 cm³ deficit, no 3x3, 0 hulls.
- #4 at [44, 66]: 29 cells, 3.493 cm³ deficit, remaining budget, 0 hulls.
- #5 at [52, 2]: 28 cells, 25.845 cm³ deficit, no 3x3, 0 hulls.
- #6 at [67, 69]: 53 cells, 5.731 cm³ deficit, accepted, 1 hulls.
- #7 at [71, 6]: 2122 cells, 431.808 cm³ deficit, accepted, 5 hulls.
- #8 at [71, 87]: 354 cells, 51.851 cm³ deficit, accepted, 1 hulls.
- #9 at [73, 1]: 3 cells, 1.759 cm³ deficit, no 3x3, 0 hulls.
- #10 at [85, 0]: 111 cells, 17.233 cm³ deficit, accepted, 1 hulls.
- #11 at [106, 100]: 5 cells, 1.220 cm³ deficit, no 3x3, 0 hulls.
- #12 at [119, 99]: 4 cells, 1.990 cm³ deficit, no 3x3, 0 hulls.
- #13 at [121, 2]: 5 cells, 4.979 cm³ deficit, no 3x3, 0 hulls.
- #14 at [125, 97]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
back: 10/11 patches, 10 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3692, 'max_short_mm': 17.4188, 'phantom_cells': 609, 'max_phantom_mm': 10.1402}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.0868, 'phantom_cells': 609, 'max_phantom_mm': 10.1402}.

- #1 at [4, 171]: 422 cells, 107.399 cm³ deficit, accepted, 1 hulls.
- #2 at [5, 120]: 445 cells, 78.969 cm³ deficit, accepted, 1 hulls.
- #3 at [22, 123]: 952 cells, 212.351 cm³ deficit, accepted, 1 hulls.
- #4 at [45, 123]: 173 cells, 19.241 cm³ deficit, accepted, 1 hulls.
- #5 at [45, 185]: 161 cells, 27.296 cm³ deficit, accepted, 1 hulls.
- #6 at [53, 123]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #7 at [64, 190]: 95 cells, 17.276 cm³ deficit, accepted, 1 hulls.
- #8 at [66, 123]: 699 cells, 136.936 cm³ deficit, accepted, 1 hulls.
- #9 at [84, 123]: 622 cells, 144.072 cm³ deficit, accepted, 1 hulls.
- #10 at [85, 196]: 32 cells, 4.861 cm³ deficit, accepted, 1 hulls.
- #11 at [86, 122]: 90 cells, 11.188 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 64 convex hulls including 18 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
