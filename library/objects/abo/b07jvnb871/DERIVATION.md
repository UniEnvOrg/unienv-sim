# ABO B07JVNB871: teal armless chair on metal legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

11 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 11 → 11 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 3.1227115 of 3.1232838 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07jvp2c7m`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 11 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/9 patches, 6 hulls; skipped 3 without a hit and 4 with d>80 mm. Before {'missing': 3, 'short_cells': 6611, 'max_short_mm': 213.2292, 'phantom_cells': 0, 'max_phantom_mm': 1.6359}; after {'missing': 3, 'short_cells': 55, 'max_short_mm': 213.2292, 'phantom_cells': 0, 'max_phantom_mm': 1.6359}.

- #1 at [34, 3]: 27 cells, 18.504 cm³ deficit, no 3x3, 0 hulls.
- #2 at [34, 28]: 1780 cells, 238.212 cm³ deficit, accepted, 1 hulls.
- #3 at [34, 131]: 118 cells, 31.102 cm³ deficit, accepted, 1 hulls.
- #4 at [44, 109]: 949 cells, 129.807 cm³ deficit, accepted, 1 hulls.
- #5 at [52, 12]: 98 cells, 10.436 cm³ deficit, accepted, 1 hulls.
- #6 at [63, 17]: 3233 cells, 405.735 cm³ deficit, accepted, 1 hulls.
- #7 at [93, 2]: 8 cells, 1.856 cm³ deficit, no 3x3, 0 hulls.
- #8 at [113, 2]: 16 cells, 6.034 cm³ deficit, no 3x3, 0 hulls.
- #9 at [130, 17]: 378 cells, 89.887 cm³ deficit, accepted, 1 hulls.
back: 6/8 patches, 6 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 1393, 'max_short_mm': 31.1829, 'phantom_cells': 0, 'max_phantom_mm': 2.1083}; after {'missing': 3, 'short_cells': 4, 'max_short_mm': 7.1498, 'phantom_cells': 0, 'max_phantom_mm': 2.2292}.

- #1 at [3, 99]: 142 cells, 42.849 cm³ deficit, accepted, 1 hulls.
- #2 at [6, 127]: 194 cells, 53.674 cm³ deficit, accepted, 1 hulls.
- #3 at [13, 119]: 3 cells, 0.313 cm³ deficit, no 3x3, 0 hulls.
- #4 at [17, 99]: 351 cells, 45.904 cm³ deficit, accepted, 1 hulls.
- #5 at [61, 109]: 539 cells, 66.889 cm³ deficit, accepted, 1 hulls.
- #6 at [114, 99]: 81 cells, 9.984 cm³ deficit, accepted, 1 hulls.
- #7 at [129, 99]: 82 cells, 11.739 cm³ deficit, accepted, 1 hulls.
- #8 at [130, 128]: 1 cells, 0.179 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 23 convex hulls including 12 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
