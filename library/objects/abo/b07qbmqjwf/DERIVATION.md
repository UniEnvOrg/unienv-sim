# ABO B07QBMQJWF: amazon brand – stone & beam abigail leather sofa couch, saddle brown

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

16 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 16 → 16 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 16.4052541 of 16.4052541 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 16 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/10 patches, 12 hulls; skipped 5 without a hit and 259 with d>80 mm. Before {'missing': 5, 'short_cells': 35144, 'max_short_mm': 161.0185, 'phantom_cells': 0, 'max_phantom_mm': 2.1886}; after {'missing': 5, 'short_cells': 241, 'max_short_mm': 161.0185, 'phantom_cells': 14, 'max_phantom_mm': 4.2}.

- #1 at [65, 37]: 34817 cells, 7802.689 cm³ deficit, accepted, 11 hulls.
- #2 at [70, 229]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 230]: 2 cells, 0.265 cm³ deficit, no 3x3, 0 hulls.
- #4 at [79, 385]: 5 cells, 0.602 cm³ deficit, no 3x3, 0 hulls.
- #5 at [80, 373]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #6 at [80, 380]: 5 cells, 0.657 cm³ deficit, no 3x3, 0 hulls.
- #7 at [193, 222]: 40 cells, 9.010 cm³ deficit, accepted, 1 hulls.
- #8 at [196, 42]: 9 cells, 1.652 cm³ deficit, no 3x3, 0 hulls.
- #9 at [197, 388]: 1 cells, 0.274 cm³ deficit, no 3x3, 0 hulls.
- #10 at [198, 49]: 4 cells, 0.829 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 2 hulls; skipped 7 without a hit and 0 with d>80 mm. Before {'missing': 7, 'short_cells': 11088, 'max_short_mm': 29.1367, 'phantom_cells': 0, 'max_phantom_mm': 1.2526}; after {'missing': 7, 'short_cells': 5, 'max_short_mm': 19.6824, 'phantom_cells': 0, 'max_phantom_mm': 2.5285}.

- #1 at [36, 98]: 11083 cells, 3504.045 cm³ deficit, accepted, 2 hulls.
- #2 at [55, 174]: 2 cells, 0.959 cm³ deficit, no 3x3, 0 hulls.
- #3 at [378, 174]: 3 cells, 1.439 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 30 convex hulls including 14 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
