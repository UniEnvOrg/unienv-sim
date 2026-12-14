# ABO B07HZ57QD3: amazon brand – rivet goodwin modern sofa, charcoal grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 32 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.8352141 of 14.8352141 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hz1lxvc`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/20 patches, 9 hulls; skipped 40 without a hit and 56 with d>80 mm. Before {'missing': 40, 'short_cells': 25074, 'max_short_mm': 173.7128, 'phantom_cells': 182, 'max_phantom_mm': 9.9137}; after {'missing': 40, 'short_cells': 16700, 'max_short_mm': 173.7128, 'phantom_cells': 182, 'max_phantom_mm': 9.9137}.

- #1 at [64, 157]: 1 cells, 0.799 cm³ deficit, no 3x3, 0 hulls.
- #2 at [64, 291]: 2 cells, 2.003 cm³ deficit, no 3x3, 0 hulls.
- #3 at [69, 0]: 16578 cells, 3429.184 cm³ deficit, remaining budget, 0 hulls.
- #4 at [70, 296]: 5412 cells, 1038.409 cm³ deficit, accepted, 1 hulls.
- #5 at [71, 28]: 1391 cells, 256.719 cm³ deficit, accepted, 2 hulls.
- #6 at [139, 26]: 2 cells, 0.223 cm³ deficit, no 3x3, 0 hulls.
- #7 at [139, 378]: 139 cells, 14.685 cm³ deficit, accepted, 1 hulls.
- #8 at [140, 320]: 112 cells, 12.886 cm³ deficit, accepted, 1 hulls.
- #9 at [140, 422]: 2 cells, 0.356 cm³ deficit, no 3x3, 0 hulls.
- #10 at [141, 25]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.
- #11 at [143, 23]: 10 cells, 2.421 cm³ deficit, no 3x3, 0 hulls.
- #12 at [143, 69]: 5 cells, 0.503 cm³ deficit, no 3x3, 0 hulls.
- #13 at [144, 422]: 5 cells, 1.022 cm³ deficit, no 3x3, 0 hulls.
- #14 at [148, 408]: 9 cells, 9.609 cm³ deficit, no 3x3, 0 hulls.
- #15 at [149, 418]: 7 cells, 5.785 cm³ deficit, no 3x3, 0 hulls.
- #16 at [154, 416]: 554 cells, 155.352 cm³ deficit, accepted, 1 hulls.
- #17 at [168, 184]: 730 cells, 101.625 cm³ deficit, accepted, 2 hulls.
- #18 at [173, 165]: 36 cells, 4.247 cm³ deficit, accepted, 1 hulls.
- #19 at [178, 160]: 21 cells, 5.784 cm³ deficit, no 3x3, 0 hulls.
- #20 at [180, 146]: 1 cells, 1.067 cm³ deficit, no 3x3, 0 hulls.
back: 1/5 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4341, 'max_short_mm': 36.2478, 'phantom_cells': 110, 'max_phantom_mm': 6.9852}; after {'missing': 0, 'short_cells': 51, 'max_short_mm': 36.2478, 'phantom_cells': 110, 'max_phantom_mm': 6.9852}.

- #1 at [157, 125]: 7 cells, 0.860 cm³ deficit, no 3x3, 0 hulls.
- #2 at [157, 123]: 4290 cells, 1524.856 cm³ deficit, accepted, 1 hulls.
- #3 at [269, 141]: 2 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #4 at [291, 111]: 38 cells, 6.992 cm³ deficit, no 3x3, 0 hulls.
- #5 at [292, 174]: 4 cells, 3.589 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 58 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
