# ABO B07JKJMTZ9: turquoise dining chair with wood legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 1.5379120 of 1.5379120 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07jjyzps1`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/13 patches, 1 hulls; skipped 25 without a hit and 5 with d>80 mm. Before {'missing': 25, 'short_cells': 430, 'max_short_mm': 320.3068, 'phantom_cells': 3, 'max_phantom_mm': 15.6282}; after {'missing': 25, 'short_cells': 32, 'max_short_mm': 320.3068, 'phantom_cells': 3, 'max_phantom_mm': 15.6282}.

- #1 at [29, 21]: 6 cells, 5.333 cm³ deficit, no 3x3, 0 hulls.
- #2 at [33, 20]: 2 cells, 1.163 cm³ deficit, no 3x3, 0 hulls.
- #3 at [35, 19]: 1 cells, 0.540 cm³ deficit, no 3x3, 0 hulls.
- #4 at [35, 94]: 1 cells, 0.171 cm³ deficit, no 3x3, 0 hulls.
- #5 at [39, 18]: 1 cells, 0.177 cm³ deficit, no 3x3, 0 hulls.
- #6 at [39, 95]: 1 cells, 0.178 cm³ deficit, no 3x3, 0 hulls.
- #7 at [45, 96]: 2 cells, 0.329 cm³ deficit, no 3x3, 0 hulls.
- #8 at [64, 15]: 3 cells, 3.099 cm³ deficit, no 3x3, 0 hulls.
- #9 at [88, 100]: 1 cells, 0.257 cm³ deficit, no 3x3, 0 hulls.
- #10 at [89, 13]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #11 at [94, 101]: 3 cells, 2.177 cm³ deficit, no 3x3, 0 hulls.
- #12 at [95, 21]: 398 cells, 90.594 cm³ deficit, accepted, 1 hulls.
- #13 at [96, 12]: 5 cells, 0.807 cm³ deficit, no 3x3, 0 hulls.
back: 2/12 patches, 2 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 215, 'max_short_mm': 16.3553, 'phantom_cells': 239, 'max_phantom_mm': 17.7747}; after {'missing': 4, 'short_cells': 69, 'max_short_mm': 16.3553, 'phantom_cells': 239, 'max_phantom_mm': 17.7747}.

- #1 at [11, 144]: 11 cells, 1.488 cm³ deficit, no 3x3, 0 hulls.
- #2 at [17, 152]: 1 cells, 0.409 cm³ deficit, no 3x3, 0 hulls.
- #3 at [29, 144]: 14 cells, 1.473 cm³ deficit, no 3x3, 0 hulls.
- #4 at [49, 155]: 5 cells, 1.018 cm³ deficit, no 3x3, 0 hulls.
- #5 at [60, 155]: 8 cells, 0.834 cm³ deficit, no 3x3, 0 hulls.
- #6 at [68, 139]: 91 cells, 11.130 cm³ deficit, accepted, 1 hulls.
- #7 at [82, 133]: 55 cells, 6.135 cm³ deficit, accepted, 1 hulls.
- #8 at [89, 119]: 6 cells, 0.621 cm³ deficit, no 3x3, 0 hulls.
- #9 at [93, 122]: 20 cells, 2.547 cm³ deficit, no 3x3, 0 hulls.
- #10 at [100, 149]: 1 cells, 0.155 cm³ deficit, no 3x3, 0 hulls.
- #11 at [101, 147]: 2 cells, 0.364 cm³ deficit, no 3x3, 0 hulls.
- #12 at [102, 145]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 51 convex hulls including 3 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
