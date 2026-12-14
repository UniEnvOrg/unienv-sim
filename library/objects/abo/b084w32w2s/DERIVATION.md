# ABO B084W32W2S: dark blue green textured chair with a flared back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.8023559 of 1.8023559 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b084w2sxvy`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/13 patches, 6 hulls; skipped 1 without a hit and 1 with d>80 mm. Before {'missing': 1, 'short_cells': 4392, 'max_short_mm': 111.3029, 'phantom_cells': 11, 'max_phantom_mm': 19.131}; after {'missing': 1, 'short_cells': 51, 'max_short_mm': 111.3029, 'phantom_cells': 11, 'max_phantom_mm': 19.131}.

- #1 at [46, 30]: 1780 cells, 226.634 cm³ deficit, accepted, 3 hulls.
- #2 at [47, 12]: 5 cells, 0.651 cm³ deficit, no 3x3, 0 hulls.
- #3 at [50, 26]: 6 cells, 0.792 cm³ deficit, no 3x3, 0 hulls.
- #4 at [50, 84]: 618 cells, 91.206 cm³ deficit, accepted, 1 hulls.
- #5 at [51, 17]: 5 cells, 0.741 cm³ deficit, no 3x3, 0 hulls.
- #6 at [51, 23]: 2 cells, 0.332 cm³ deficit, no 3x3, 0 hulls.
- #7 at [51, 80]: 1 cells, 0.174 cm³ deficit, no 3x3, 0 hulls.
- #8 at [51, 84]: 3 cells, 0.382 cm³ deficit, no 3x3, 0 hulls.
- #9 at [53, 4]: 1943 cells, 384.195 cm³ deficit, accepted, 2 hulls.
- #10 at [115, 3]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #11 at [122, 101]: 2 cells, 0.227 cm³ deficit, no 3x3, 0 hulls.
- #12 at [123, 2]: 2 cells, 0.693 cm³ deficit, no 3x3, 0 hulls.
- #13 at [124, 3]: 22 cells, 4.856 cm³ deficit, no 3x3, 0 hulls.
back: 4/20 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 597, 'max_short_mm': 57.65, 'phantom_cells': 240, 'max_phantom_mm': 16.4405}; after {'missing': 0, 'short_cells': 105, 'max_short_mm': 57.65, 'phantom_cells': 240, 'max_phantom_mm': 16.4405}.

- #1 at [1, 176]: 38 cells, 7.368 cm³ deficit, accepted, 1 hulls.
- #2 at [8, 191]: 42 cells, 5.424 cm³ deficit, accepted, 1 hulls.
- #3 at [11, 164]: 3 cells, 0.360 cm³ deficit, no 3x3, 0 hulls.
- #4 at [12, 151]: 24 cells, 2.888 cm³ deficit, no 3x3, 0 hulls.
- #5 at [16, 188]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #6 at [17, 153]: 80 cells, 9.434 cm³ deficit, accepted, 1 hulls.
- #7 at [17, 171]: 14 cells, 1.431 cm³ deficit, no 3x3, 0 hulls.
- #8 at [17, 187]: 2 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #9 at [19, 186]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #10 at [73, 148]: 35 cells, 4.241 cm³ deficit, no 3x3, 0 hulls.
- #11 at [76, 153]: 332 cells, 53.593 cm³ deficit, accepted, 1 hulls.
- #12 at [83, 185]: 1 cells, 1.441 cm³ deficit, no 3x3, 0 hulls.
- #13 at [88, 188]: 1 cells, 0.359 cm³ deficit, no 3x3, 0 hulls.
- #14 at [90, 155]: 3 cells, 0.327 cm³ deficit, no 3x3, 0 hulls.
- #15 at [90, 189]: 1 cells, 0.311 cm³ deficit, no 3x3, 0 hulls.
- #16 at [91, 160]: 3 cells, 0.321 cm³ deficit, no 3x3, 0 hulls.
- #17 at [91, 194]: 5 cells, 0.592 cm³ deficit, no 3x3, 0 hulls.
- #18 at [95, 195]: 2 cells, 0.250 cm³ deficit, no 3x3, 0 hulls.
- #19 at [97, 193]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #20 at [100, 189]: 8 cells, 1.063 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 58 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
