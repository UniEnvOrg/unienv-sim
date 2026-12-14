# ABO B07HZ6GJC2: amazon brand – stone & beam bagley sectional component, right facing loveseat, fabric, linen

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 12.5915738 of 12.5922365 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hz8lnns`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/19 patches, 11 hulls; skipped 8 without a hit and 50 with d>80 mm. Before {'missing': 8, 'short_cells': 17667, 'max_short_mm': 164.2767, 'phantom_cells': 0, 'max_phantom_mm': 2.7767}; after {'missing': 8, 'short_cells': 1129, 'max_short_mm': 161.932, 'phantom_cells': 6, 'max_phantom_mm': 4.3252}.

- #1 at [64, 0]: 4 cells, 0.847 cm³ deficit, no 3x3, 0 hulls.
- #2 at [67, 122]: 1 cells, 1.096 cm³ deficit, no 3x3, 0 hulls.
- #3 at [69, 2]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #4 at [70, 2]: 783 cells, 133.128 cm³ deficit, remaining budget, 0 hulls.
- #5 at [70, 119]: 2 cells, 0.284 cm³ deficit, no 3x3, 0 hulls.
- #6 at [72, 10]: 16534 cells, 3304.541 cm³ deficit, accepted, 11 hulls.
- #7 at [74, 146]: 250 cells, 35.522 cm³ deficit, remaining budget, 0 hulls.
- #8 at [81, 0]: 2 cells, 1.269 cm³ deficit, no 3x3, 0 hulls.
- #9 at [92, 163]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #10 at [124, 200]: 2 cells, 0.201 cm³ deficit, no 3x3, 0 hulls.
- #11 at [125, 219]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #12 at [156, 123]: 4 cells, 0.749 cm³ deficit, no 3x3, 0 hulls.
- #13 at [163, 123]: 15 cells, 1.787 cm³ deficit, no 3x3, 0 hulls.
- #14 at [183, 124]: 1 cells, 0.244 cm³ deficit, no 3x3, 0 hulls.
- #15 at [188, 4]: 4 cells, 0.614 cm³ deficit, no 3x3, 0 hulls.
- #16 at [188, 243]: 4 cells, 0.637 cm³ deficit, no 3x3, 0 hulls.
- #17 at [190, 122]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #18 at [192, 6]: 5 cells, 0.670 cm³ deficit, no 3x3, 0 hulls.
- #19 at [193, 115]: 2 cells, 0.320 cm³ deficit, no 3x3, 0 hulls.
back: 3/6 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3993, 'max_short_mm': 23.184, 'phantom_cells': 0, 'max_phantom_mm': 1.7913}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 8.4359, 'phantom_cells': 0, 'max_phantom_mm': 3.4309}.

- #1 at [6, 147]: 2569 cells, 716.119 cm³ deficit, accepted, 3 hulls.
- #2 at [117, 193]: 1 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #3 at [124, 188]: 3 cells, 0.475 cm³ deficit, no 3x3, 0 hulls.
- #4 at [125, 154]: 284 cells, 76.043 cm³ deficit, accepted, 1 hulls.
- #5 at [127, 173]: 1133 cells, 282.107 cm³ deficit, accepted, 1 hulls.
- #6 at [197, 187]: 3 cells, 0.320 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy chair label corrected: the scan and listing show a sofa. No change to scan size.
