# ABO B07VQSW39Z: amazon brand - movian ticino - 2.5 seater sofa - - light grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 12 unchanged existing pieces + 23 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 11/13 patches, 14 hulls; skipped 44 without a hit and 98 with d>80 mm. Before {'missing': 44, 'short_cells': 15889, 'max_short_mm': 151.8983, 'phantom_cells': 0, 'max_phantom_mm': 1.1906}; after {'missing': 44, 'short_cells': 85, 'max_short_mm': 151.8983, 'phantom_cells': 0, 'max_phantom_mm': 3.7432}.

- #1 at [51, 212]: 1390 cells, 485.289 cm³ deficit, accepted, 4 hulls.
- #2 at [54, 25]: 481 cells, 155.049 cm³ deficit, accepted, 1 hulls.
- #3 at [54, 407]: 565 cells, 182.689 cm³ deficit, accepted, 1 hulls.
- #4 at [56, 223]: 5061 cells, 710.725 cm³ deficit, accepted, 1 hulls.
- #5 at [64, 53]: 6343 cells, 844.847 cm³ deficit, accepted, 1 hulls.
- #6 at [81, 386]: 626 cells, 78.934 cm³ deficit, accepted, 1 hulls.
- #7 at [101, 37]: 5 cells, 0.516 cm³ deficit, no 3x3, 0 hulls.
- #8 at [124, 57]: 344 cells, 36.052 cm³ deficit, accepted, 1 hulls.
- #9 at [124, 253]: 344 cells, 36.055 cm³ deficit, accepted, 1 hulls.
- #10 at [155, 172]: 41 cells, 4.236 cm³ deficit, accepted, 1 hulls.
- #11 at [155, 367]: 43 cells, 4.439 cm³ deficit, accepted, 1 hulls.
- #12 at [170, 30]: 547 cells, 122.065 cm³ deficit, accepted, 1 hulls.
- #13 at [173, 223]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
back: 6/9 patches, 9 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 3602, 'max_short_mm': 43.9981, 'phantom_cells': 39, 'max_phantom_mm': 114.6501}; after {'missing': 4, 'short_cells': 36, 'max_short_mm': 8.8381, 'phantom_cells': 100, 'max_phantom_mm': 114.6501}.

- #1 at [23, 126]: 45 cells, 5.922 cm³ deficit, accepted, 1 hulls.
- #2 at [26, 105]: 2 cells, 0.435 cm³ deficit, no 3x3, 0 hulls.
- #3 at [27, 112]: 1023 cells, 206.066 cm³ deficit, accepted, 2 hulls.
- #4 at [198, 108]: 590 cells, 132.226 cm³ deficit, accepted, 2 hulls.
- #5 at [220, 105]: 511 cells, 188.483 cm³ deficit, accepted, 2 hulls.
- #6 at [224, 163]: 454 cells, 79.845 cm³ deficit, accepted, 1 hulls.
- #7 at [322, 104]: 943 cells, 242.968 cm³ deficit, accepted, 1 hulls.
- #8 at [336, 170]: 32 cells, 4.769 cm³ deficit, no 3x3, 0 hulls.
- #9 at [407, 174]: 2 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 35 convex hulls including 23 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
