# ABO B072FVHS9G: amazon brand – rivet sloane mid-century modern sofa with tufted back, pebble

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 27 → 27 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 12.5028035 of 12.5094800 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 27 unchanged existing pieces + 30 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 11/15 patches, 13 hulls; skipped 7 without a hit and 78 with d>80 mm. Before {'missing': 7, 'short_cells': 23809, 'max_short_mm': 172.8988, 'phantom_cells': 202, 'max_phantom_mm': 115.494}; after {'missing': 7, 'short_cells': 96, 'max_short_mm': 172.8988, 'phantom_cells': 202, 'max_phantom_mm': 115.494}.

- #1 at [63, 26]: 3678 cells, 563.175 cm³ deficit, accepted, 1 hulls.
- #2 at [63, 149]: 3963 cells, 943.472 cm³ deficit, accepted, 3 hulls.
- #3 at [63, 209]: 4160 cells, 661.831 cm³ deficit, accepted, 1 hulls.
- #4 at [63, 363]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [63, 336]: 3034 cells, 481.827 cm³ deficit, accepted, 1 hulls.
- #6 at [67, 252]: 2109 cells, 309.115 cm³ deficit, accepted, 1 hulls.
- #7 at [68, 88]: 2141 cells, 318.929 cm³ deficit, accepted, 1 hulls.
- #8 at [83, 26]: 5 cells, 0.573 cm³ deficit, no 3x3, 0 hulls.
- #9 at [136, 75]: 1786 cells, 255.405 cm³ deficit, accepted, 1 hulls.
- #10 at [136, 224]: 2356 cells, 337.873 cm³ deficit, accepted, 1 hulls.
- #11 at [169, 43]: 121 cells, 13.874 cm³ deficit, accepted, 1 hulls.
- #12 at [180, 156]: 188 cells, 24.696 cm³ deficit, accepted, 1 hulls.
- #13 at [180, 342]: 177 cells, 23.486 cm³ deficit, accepted, 1 hulls.
- #14 at [189, 48]: 5 cells, 0.526 cm³ deficit, no 3x3, 0 hulls.
- #15 at [189, 230]: 7 cells, 0.728 cm³ deficit, no 3x3, 0 hulls.
back: 8/8 patches, 17 hulls; skipped 1 without a hit and 125 with d>80 mm. Before {'missing': 1, 'short_cells': 5140, 'max_short_mm': 187.686, 'phantom_cells': 4648, 'max_phantom_mm': 133.5305}; after {'missing': 1, 'short_cells': 125, 'max_short_mm': 187.686, 'phantom_cells': 4977, 'max_phantom_mm': 133.5305}.

- #1 at [26, 106]: 663 cells, 234.752 cm³ deficit, accepted, 2 hulls.
- #2 at [37, 146]: 1986 cells, 306.372 cm³ deficit, accepted, 8 hulls.
- #3 at [208, 153]: 347 cells, 48.861 cm³ deficit, accepted, 1 hulls.
- #4 at [254, 156]: 298 cells, 45.001 cm³ deficit, accepted, 1 hulls.
- #5 at [269, 115]: 122 cells, 13.092 cm³ deficit, accepted, 1 hulls.
- #6 at [299, 106]: 1073 cells, 271.394 cm³ deficit, accepted, 2 hulls.
- #7 at [302, 113]: 286 cells, 34.446 cm³ deficit, accepted, 1 hulls.
- #8 at [344, 112]: 240 cells, 30.719 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 57 convex hulls including 30 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
