# ABO B07P8STHQ1: amazon brand – stone & beam lauren down-filled oversized leather loveseat with hardwood frame, cognac

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 39 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 8 → 8. Baseline covered scan area 13.9989778 of 13.9989778 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07pbzvph2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 10/25 patches, 14 hulls; skipped 6 without a hit and 64 with d>80 mm. Before {'missing': 6, 'short_cells': 19767, 'max_short_mm': 250.458, 'phantom_cells': 726, 'max_phantom_mm': 123.2082}; after {'missing': 6, 'short_cells': 442, 'max_short_mm': 250.458, 'phantom_cells': 726, 'max_phantom_mm': 123.2082}.

- #1 at [87, 319]: 2 cells, 0.924 cm³ deficit, no 3x3, 0 hulls.
- #2 at [90, 319]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #3 at [97, 318]: 83 cells, 13.040 cm³ deficit, no 3x3, 0 hulls.
- #4 at [99, 105]: 2177 cells, 331.026 cm³ deficit, accepted, 1 hulls.
- #5 at [99, 240]: 2150 cells, 324.143 cm³ deficit, accepted, 1 hulls.
- #6 at [102, 68]: 432 cells, 49.350 cm³ deficit, accepted, 1 hulls.
- #7 at [102, 203]: 470 cells, 54.626 cm³ deficit, accepted, 1 hulls.
- #8 at [105, 187]: 76 cells, 8.762 cm³ deficit, no 3x3, 0 hulls.
- #9 at [107, 169]: 675 cells, 107.366 cm³ deficit, accepted, 1 hulls.
- #10 at [111, 193]: 456 cells, 61.221 cm³ deficit, accepted, 1 hulls.
- #11 at [129, 56]: 30 cells, 6.114 cm³ deficit, no 3x3, 0 hulls.
- #12 at [161, 148]: 106 cells, 13.499 cm³ deficit, accepted, 1 hulls.
- #13 at [161, 188]: 3 cells, 0.352 cm³ deficit, no 3x3, 0 hulls.
- #14 at [161, 191]: 11 cells, 1.216 cm³ deficit, no 3x3, 0 hulls.
- #15 at [165, 8]: 6833 cells, 1514.410 cm³ deficit, accepted, 5 hulls.
- #16 at [165, 206]: 161 cells, 25.885 cm³ deficit, accepted, 1 hulls.
- #17 at [171, 305]: 30 cells, 8.803 cm³ deficit, remaining budget, 0 hulls.
- #18 at [174, 65]: 9 cells, 9.423 cm³ deficit, no 3x3, 0 hulls.
- #19 at [174, 104]: 92 cells, 11.790 cm³ deficit, remaining budget, 0 hulls.
- #20 at [174, 258]: 15 cells, 1.603 cm³ deficit, no 3x3, 0 hulls.
- #21 at [177, 363]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #22 at [183, 198]: 5863 cells, 1428.899 cm³ deficit, accepted, 1 hulls.
- #23 at [189, 205]: 25 cells, 2.616 cm³ deficit, remaining budget, 0 hulls.
- #24 at [224, 185]: 1 cells, 0.367 cm³ deficit, no 3x3, 0 hulls.
- #25 at [225, 191]: 1 cells, 0.146 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 960, 'max_short_mm': 28.1569, 'phantom_cells': 0, 'max_phantom_mm': 1.7676}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.3504, 'phantom_cells': 0, 'max_phantom_mm': 2.8969}.

- #1 at [25, 159]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #2 at [26, 162]: 959 cells, 323.144 cm³ deficit, accepted, 2 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
