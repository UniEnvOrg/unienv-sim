# ABO B084S1DM72: blue grey dining chair with wooden legs and an open back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 23 → 23 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.3580138 of 1.3580138 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b084s12myc`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 23 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/8 patches, 4 hulls; skipped 23 without a hit and 0 with d>80 mm. Before {'missing': 23, 'short_cells': 1662, 'max_short_mm': 72.3577, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 23, 'short_cells': 27, 'max_short_mm': 51.3298, 'phantom_cells': 0, 'max_phantom_mm': 1.6777}.

- #1 at [29, 2]: 462 cells, 249.784 cm³ deficit, accepted, 1 hulls.
- #2 at [29, 43]: 423 cells, 47.574 cm³ deficit, accepted, 1 hulls.
- #3 at [29, 87]: 3 cells, 1.673 cm³ deficit, no 3x3, 0 hulls.
- #4 at [30, 85]: 518 cells, 124.117 cm³ deficit, accepted, 1 hulls.
- #5 at [31, 15]: 4 cells, 0.409 cm³ deficit, no 3x3, 0 hulls.
- #6 at [95, 0]: 17 cells, 5.575 cm³ deficit, no 3x3, 0 hulls.
- #7 at [107, 27]: 232 cells, 38.609 cm³ deficit, accepted, 1 hulls.
- #8 at [111, 5]: 3 cells, 0.795 cm³ deficit, no 3x3, 0 hulls.
back: 2/9 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 226, 'max_short_mm': 7.6556, 'phantom_cells': 1, 'max_phantom_mm': 4.016}; after {'missing': 0, 'short_cells': 40, 'max_short_mm': 7.402, 'phantom_cells': 1, 'max_phantom_mm': 4.016}.

- #1 at [4, 146]: 174 cells, 24.171 cm³ deficit, accepted, 1 hulls.
- #2 at [4, 165]: 2 cells, 0.225 cm³ deficit, no 3x3, 0 hulls.
- #3 at [9, 132]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #4 at [37, 160]: 12 cells, 1.463 cm³ deficit, accepted, 1 hulls.
- #5 at [60, 162]: 2 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #6 at [89, 132]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #7 at [90, 110]: 11 cells, 1.248 cm³ deficit, no 3x3, 0 hulls.
- #8 at [91, 132]: 2 cells, 0.239 cm³ deficit, no 3x3, 0 hulls.
- #9 at [96, 148]: 21 cells, 2.844 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 29 convex hulls including 6 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
