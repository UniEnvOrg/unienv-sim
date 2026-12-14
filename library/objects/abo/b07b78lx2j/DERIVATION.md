# ABO B07B78LX2J: grey upholstered dining chair with wood legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

25 bounded convex pieces. Connected components subdivided by 19 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 25 → 25 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.3842848 of 1.3842848 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07b7b6pl8`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 25 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/11 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 927, 'max_short_mm': 20.0762, 'phantom_cells': 497, 'max_phantom_mm': 7.7919}; after {'missing': 0, 'short_cells': 34, 'max_short_mm': 5.0866, 'phantom_cells': 497, 'max_phantom_mm': 7.7919}.

- #1 at [32, 16]: 58 cells, 7.478 cm³ deficit, accepted, 1 hulls.
- #2 at [32, 90]: 61 cells, 7.809 cm³ deficit, accepted, 1 hulls.
- #3 at [33, 61]: 15 cells, 1.526 cm³ deficit, no 3x3, 0 hulls.
- #4 at [38, 6]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #5 at [46, 79]: 478 cells, 67.518 cm³ deficit, accepted, 1 hulls.
- #6 at [48, 13]: 14 cells, 1.549 cm³ deficit, no 3x3, 0 hulls.
- #7 at [87, 5]: 34 cells, 3.912 cm³ deficit, accepted, 1 hulls.
- #8 at [94, 17]: 202 cells, 28.548 cm³ deficit, accepted, 1 hulls.
- #9 at [110, 1]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #10 at [110, 70]: 60 cells, 11.597 cm³ deficit, accepted, 1 hulls.
- #11 at [111, 2]: 3 cells, 0.349 cm³ deficit, no 3x3, 0 hulls.
back: 2/8 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 277, 'max_short_mm': 8.9952, 'phantom_cells': 2061, 'max_phantom_mm': 8.6863}; after {'missing': 0, 'short_cells': 54, 'max_short_mm': 7.631, 'phantom_cells': 2061, 'max_phantom_mm': 8.6863}.

- #1 at [6, 127]: 3 cells, 0.371 cm³ deficit, no 3x3, 0 hulls.
- #2 at [7, 136]: 22 cells, 3.088 cm³ deficit, no 3x3, 0 hulls.
- #3 at [8, 172]: 9 cells, 1.042 cm³ deficit, no 3x3, 0 hulls.
- #4 at [13, 132]: 38 cells, 3.898 cm³ deficit, accepted, 1 hulls.
- #5 at [39, 148]: 9 cells, 0.958 cm³ deficit, no 3x3, 0 hulls.
- #6 at [41, 184]: 6 cells, 0.843 cm³ deficit, no 3x3, 0 hulls.
- #7 at [86, 130]: 185 cells, 27.964 cm³ deficit, accepted, 1 hulls.
- #8 at [92, 109]: 5 cells, 0.701 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 33 convex hulls including 8 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
