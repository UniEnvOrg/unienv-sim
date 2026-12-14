# ABO B07VNLB6Z4: an amazon brand - movian ribe - 3 seater sofa - - grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

41 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Seat height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 41 unchanged existing pieces + 20 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/12 patches, 15 hulls; skipped 1 without a hit and 167 with d>80 mm. Before {'missing': 1, 'short_cells': 23807, 'max_short_mm': 167.9328, 'phantom_cells': 161, 'max_phantom_mm': 28.1313}; after {'missing': 1, 'short_cells': 1916, 'max_short_mm': 167.9328, 'phantom_cells': 161, 'max_phantom_mm': 28.1313}.

- #1 at [64, 45]: 1 cells, 0.401 cm³ deficit, no 3x3, 0 hulls.
- #2 at [64, 354]: 2 cells, 2.878 cm³ deficit, no 3x3, 0 hulls.
- #3 at [65, 71]: 16683 cells, 3258.579 cm³ deficit, accepted, 13 hulls.
- #4 at [67, 353]: 8 cells, 9.257 cm³ deficit, no 3x3, 0 hulls.
- #5 at [68, 46]: 1766 cells, 389.715 cm³ deficit, remaining budget, 0 hulls.
- #6 at [68, 196]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #7 at [69, 193]: 3 cells, 0.364 cm³ deficit, no 3x3, 0 hulls.
- #8 at [70, 190]: 3 cells, 0.371 cm³ deficit, no 3x3, 0 hulls.
- #9 at [102, 51]: 5136 cells, 1206.193 cm³ deficit, accepted, 1 hulls.
- #10 at [147, 178]: 21 cells, 2.206 cm³ deficit, accepted, 1 hulls.
- #11 at [155, 198]: 14 cells, 5.334 cm³ deficit, no 3x3, 0 hulls.
- #12 at [173, 197]: 2 cells, 0.244 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 5 hulls; skipped 23 without a hit and 2 with d>80 mm. Before {'missing': 23, 'short_cells': 8818, 'max_short_mm': 157.1744, 'phantom_cells': 53, 'max_phantom_mm': 80.2084}; after {'missing': 21, 'short_cells': 0, 'max_short_mm': 3.8756, 'phantom_cells': 53, 'max_phantom_mm': 80.2084}.

- #1 at [47, 116]: 8793 cells, 2500.083 cm³ deficit, accepted, 5 hulls.
- #2 at [121, 171]: 23 cells, 2.856 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 61 convex hulls including 20 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
