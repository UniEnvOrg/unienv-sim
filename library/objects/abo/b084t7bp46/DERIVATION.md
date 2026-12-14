# ABO B084T7BP46: dark grey fabric dining chair with angled wooden legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 1.4057356 of 1.4057356 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07tc2mbrl`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/24 patches, 0 hulls; skipped 37 without a hit and 0 with d>80 mm. Before {'missing': 37, 'short_cells': 113, 'max_short_mm': 23.427, 'phantom_cells': 2792, 'max_phantom_mm': 92.3197}; after {'missing': 37, 'short_cells': 113, 'max_short_mm': 23.427, 'phantom_cells': 2792, 'max_phantom_mm': 92.3197}.

- #1 at [43, 93]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #2 at [56, 9]: 3 cells, 0.371 cm³ deficit, no 3x3, 0 hulls.
- #3 at [73, 95]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #4 at [75, 2]: 2 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.
- #5 at [89, 92]: 1 cells, 0.165 cm³ deficit, no 3x3, 0 hulls.
- #6 at [90, 6]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.
- #7 at [91, 91]: 2 cells, 0.401 cm³ deficit, no 3x3, 0 hulls.
- #8 at [92, 7]: 1 cells, 0.173 cm³ deficit, no 3x3, 0 hulls.
- #9 at [93, 90]: 2 cells, 0.337 cm³ deficit, no 3x3, 0 hulls.
- #10 at [94, 8]: 1 cells, 0.185 cm³ deficit, no 3x3, 0 hulls.
- #11 at [95, 9]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #12 at [96, 10]: 14 cells, 1.833 cm³ deficit, no 3x3, 0 hulls.
- #13 at [96, 89]: 1 cells, 0.146 cm³ deficit, no 3x3, 0 hulls.
- #14 at [99, 69]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #15 at [100, 65]: 4 cells, 0.425 cm³ deficit, no 3x3, 0 hulls.
- #16 at [101, 61]: 4 cells, 0.425 cm³ deficit, no 3x3, 0 hulls.
- #17 at [102, 26]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #18 at [102, 58]: 3 cells, 0.313 cm³ deficit, no 3x3, 0 hulls.
- #19 at [102, 80]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.
- #20 at [103, 29]: 2 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #21 at [103, 54]: 3 cells, 0.310 cm³ deficit, no 3x3, 0 hulls.
- #22 at [103, 76]: 2 cells, 0.254 cm³ deficit, no 3x3, 0 hulls.
- #23 at [104, 33]: 11 cells, 1.296 cm³ deficit, no 3x3, 0 hulls.
- #24 at [104, 45]: 50 cells, 10.004 cm³ deficit, no 3x3, 0 hulls.
back: 3/6 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 397, 'max_short_mm': 16.3006, 'phantom_cells': 2485, 'max_phantom_mm': 28.7082}; after {'missing': 0, 'short_cells': 8, 'max_short_mm': 14.6242, 'phantom_cells': 2485, 'max_phantom_mm': 28.7082}.

- #1 at [11, 131]: 5 cells, 0.565 cm³ deficit, no 3x3, 0 hulls.
- #2 at [12, 141]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #3 at [13, 138]: 176 cells, 28.958 cm³ deficit, accepted, 1 hulls.
- #4 at [16, 156]: 2 cells, 0.600 cm³ deficit, no 3x3, 0 hulls.
- #5 at [17, 158]: 33 cells, 6.829 cm³ deficit, accepted, 1 hulls.
- #6 at [69, 137]: 180 cells, 36.657 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 51 convex hulls including 3 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy department label “home furniture and decor” narrowed to chair by visual review: one seat with raised back.
