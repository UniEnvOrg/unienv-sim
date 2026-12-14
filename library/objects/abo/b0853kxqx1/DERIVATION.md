# ABO B0853KXQX1: charcoal chair with a curved back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 32 → 32 (budget 64). Lost through-rays and signed premature hits: 6 → 6. Baseline covered scan area 1.2166816 of 1.2166816 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0853kr33b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 32 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/11 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1037, 'max_short_mm': 15.3578, 'phantom_cells': 0, 'max_phantom_mm': 0.191}; after {'missing': 0, 'short_cells': 103, 'max_short_mm': 15.3578, 'phantom_cells': 0, 'max_phantom_mm': 0.191}.

- #1 at [37, 35]: 23 cells, 2.401 cm³ deficit, accepted, 1 hulls.
- #2 at [38, 4]: 4 cells, 0.816 cm³ deficit, no 3x3, 0 hulls.
- #3 at [38, 93]: 9 cells, 1.493 cm³ deficit, no 3x3, 0 hulls.
- #4 at [47, 4]: 6 cells, 1.146 cm³ deficit, no 3x3, 0 hulls.
- #5 at [63, 15]: 559 cells, 68.903 cm³ deficit, accepted, 1 hulls.
- #6 at [69, 83]: 213 cells, 25.030 cm³ deficit, accepted, 1 hulls.
- #7 at [72, 2]: 139 cells, 19.514 cm³ deficit, accepted, 1 hulls.
- #8 at [90, 93]: 35 cells, 5.597 cm³ deficit, no 3x3, 0 hulls.
- #9 at [105, 17]: 13 cells, 1.335 cm³ deficit, no 3x3, 0 hulls.
- #10 at [115, 4]: 2 cells, 0.319 cm³ deficit, no 3x3, 0 hulls.
- #11 at [115, 59]: 34 cells, 5.247 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 109, 'max_short_mm': 12.0796, 'phantom_cells': 1224, 'max_phantom_mm': 12.9399}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 11.908, 'phantom_cells': 1224, 'max_phantom_mm': 12.9399}.

- #1 at [2, 155]: 8 cells, 1.674 cm³ deficit, no 3x3, 0 hulls.
- #2 at [59, 164]: 3 cells, 0.348 cm³ deficit, no 3x3, 0 hulls.
- #3 at [82, 150]: 98 cells, 14.590 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 37 convex hulls including 5 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
