# ABO B075X2WP1R: navy two-seat sofa with studded trim

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 13.5795336 of 13.6254731 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x4pt8f`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 9/24 patches, 10 hulls; skipped 40 without a hit and 4 with d>80 mm. Before {'missing': 40, 'short_cells': 17564, 'max_short_mm': 275.7666, 'phantom_cells': 1062, 'max_phantom_mm': 14.0268}; after {'missing': 40, 'short_cells': 51, 'max_short_mm': 275.7666, 'phantom_cells': 1068, 'max_phantom_mm': 14.0268}.

- #1 at [68, 163]: 2 cells, 1.661 cm³ deficit, no 3x3, 0 hulls.
- #2 at [73, 163]: 11 cells, 1.790 cm³ deficit, no 3x3, 0 hulls.
- #3 at [74, 162]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.
- #4 at [75, 25]: 5 cells, 0.556 cm³ deficit, no 3x3, 0 hulls.
- #5 at [75, 31]: 4 cells, 0.513 cm³ deficit, no 3x3, 0 hulls.
- #6 at [75, 159]: 922 cells, 163.401 cm³ deficit, accepted, 2 hulls.
- #7 at [76, 35]: 3 cells, 0.399 cm³ deficit, no 3x3, 0 hulls.
- #8 at [76, 43]: 2 cells, 0.209 cm³ deficit, no 3x3, 0 hulls.
- #9 at [76, 287]: 1 cells, 0.159 cm³ deficit, no 3x3, 0 hulls.
- #10 at [77, 25]: 1024 cells, 177.453 cm³ deficit, accepted, 1 hulls.
- #11 at [77, 66]: 4836 cells, 779.523 cm³ deficit, accepted, 1 hulls.
- #12 at [77, 171]: 3 cells, 0.371 cm³ deficit, no 3x3, 0 hulls.
- #13 at [78, 276]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #14 at [78, 279]: 2 cells, 0.231 cm³ deficit, no 3x3, 0 hulls.
- #15 at [79, 193]: 2521 cells, 404.606 cm³ deficit, accepted, 1 hulls.
- #16 at [87, 235]: 2368 cells, 373.877 cm³ deficit, accepted, 1 hulls.
- #17 at [132, 40]: 3355 cells, 579.852 cm³ deficit, accepted, 1 hulls.
- #18 at [144, 184]: 2222 cells, 290.197 cm³ deficit, accepted, 1 hulls.
- #19 at [156, 27]: 245 cells, 29.495 cm³ deficit, accepted, 1 hulls.
- #20 at [199, 162]: 21 cells, 9.091 cm³ deficit, accepted, 1 hulls.
- #21 at [201, 156]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #22 at [202, 292]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #23 at [203, 23]: 7 cells, 2.183 cm³ deficit, no 3x3, 0 hulls.
- #24 at [209, 151]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
back: 3/5 patches, 6 hulls; skipped 32 without a hit and 1 with d>80 mm. Before {'missing': 32, 'short_cells': 7011, 'max_short_mm': 118.1541, 'phantom_cells': 122, 'max_phantom_mm': 18.0824}; after {'missing': 32, 'short_cells': 78, 'max_short_mm': 118.1541, 'phantom_cells': 122, 'max_phantom_mm': 18.0824}.

- #1 at [27, 127]: 3825 cells, 1128.544 cm³ deficit, accepted, 4 hulls.
- #2 at [110, 197]: 4 cells, 0.421 cm³ deficit, no 3x3, 0 hulls.
- #3 at [164, 129]: 73 cells, 58.117 cm³ deficit, no 3x3, 0 hulls.
- #4 at [166, 129]: 2662 cells, 702.101 cm³ deficit, accepted, 1 hulls.
- #5 at [273, 138]: 446 cells, 79.768 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy department label “home furniture and decor” narrowed to sofa by visual review: broad cushion span and raised back.
