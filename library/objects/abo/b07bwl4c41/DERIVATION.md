# ABO B07BWL4C41: amazon brand – rivet sloane mid-century modern sofa with tufted back, denim

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

31 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 31 → 31 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 12.3345431 of 12.3408093 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 31 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/14 patches, 9 hulls; skipped 1 without a hit and 71 with d>80 mm. Before {'missing': 1, 'short_cells': 29539, 'max_short_mm': 206.5494, 'phantom_cells': 394, 'max_phantom_mm': 124.3998}; after {'missing': 1, 'short_cells': 4255, 'max_short_mm': 206.5494, 'phantom_cells': 394, 'max_phantom_mm': 124.3998}.

- #1 at [60, 224]: 9166 cells, 1956.040 cm³ deficit, accepted, 1 hulls.
- #2 at [61, 31]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 51]: 4051 cells, 730.358 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [61, 170]: 5653 cells, 1184.338 cm³ deficit, accepted, 2 hulls.
- #5 at [61, 236]: 2249 cells, 327.361 cm³ deficit, accepted, 2 hulls.
- #6 at [61, 379]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #7 at [62, 32]: 4 cells, 0.434 cm³ deficit, no 3x3, 0 hulls.
- #8 at [62, 377]: 2 cells, 0.214 cm³ deficit, no 3x3, 0 hulls.
- #9 at [66, 27]: 1871 cells, 334.000 cm³ deficit, accepted, 1 hulls.
- #10 at [67, 214]: 9 cells, 0.914 cm³ deficit, no 3x3, 0 hulls.
- #11 at [82, 313]: 267 cells, 30.027 cm³ deficit, accepted, 1 hulls.
- #12 at [91, 34]: 6015 cells, 1166.541 cm³ deficit, accepted, 1 hulls.
- #13 at [150, 163]: 54 cells, 5.672 cm³ deficit, accepted, 1 hulls.
- #14 at [187, 74]: 125 cells, 87.027 cm³ deficit, no 3x3, 0 hulls.
back: 9/12 patches, 12 hulls; skipped 13 without a hit and 148 with d>80 mm. Before {'missing': 13, 'short_cells': 5969, 'max_short_mm': 192.3395, 'phantom_cells': 7767, 'max_phantom_mm': 23.8271}; after {'missing': 13, 'short_cells': 187, 'max_short_mm': 192.3395, 'phantom_cells': 7820, 'max_phantom_mm': 23.8271}.

- #1 at [27, 110]: 2250 cells, 524.284 cm³ deficit, accepted, 3 hulls.
- #2 at [70, 110]: 97 cells, 10.759 cm³ deficit, accepted, 1 hulls.
- #3 at [120, 111]: 77 cells, 8.212 cm³ deficit, accepted, 1 hulls.
- #4 at [158, 155]: 598 cells, 90.284 cm³ deficit, accepted, 1 hulls.
- #5 at [167, 111]: 28 cells, 2.881 cm³ deficit, no 3x3, 0 hulls.
- #6 at [209, 151]: 598 cells, 82.357 cm³ deficit, accepted, 1 hulls.
- #7 at [255, 149]: 616 cells, 84.598 cm³ deficit, accepted, 1 hulls.
- #8 at [301, 148]: 711 cells, 99.955 cm³ deficit, accepted, 1 hulls.
- #9 at [316, 175]: 10 cells, 1.916 cm³ deficit, no 3x3, 0 hulls.
- #10 at [344, 169]: 133 cells, 21.901 cm³ deficit, accepted, 1 hulls.
- #11 at [349, 110]: 700 cells, 225.369 cm³ deficit, accepted, 2 hulls.
- #12 at [376, 172]: 3 cells, 0.429 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 52 convex hulls including 21 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
