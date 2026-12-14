# ABO B07VLFWRFV: an amazon brand - movian ribe - 2 seater sofa - cm - grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

39 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 39 unchanged existing pieces + 25 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/10 patches, 22 hulls; skipped 0 without a hit and 144 with d>80 mm. Before {'missing': 0, 'short_cells': 20285, 'max_short_mm': 166.7589, 'phantom_cells': 109, 'max_phantom_mm': 22.7813}; after {'missing': 0, 'short_cells': 101, 'max_short_mm': 166.7589, 'phantom_cells': 109, 'max_phantom_mm': 22.7813}.

- #1 at [64, 39]: 1 cells, 1.426 cm³ deficit, no 3x3, 0 hulls.
- #2 at [64, 60]: 14197 cells, 2803.896 cm³ deficit, accepted, 15 hulls.
- #3 at [64, 302]: 2 cells, 2.215 cm³ deficit, no 3x3, 0 hulls.
- #4 at [68, 39]: 1537 cells, 342.253 cm³ deficit, accepted, 5 hulls.
- #5 at [68, 166]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #6 at [69, 164]: 2 cells, 0.248 cm³ deficit, no 3x3, 0 hulls.
- #7 at [70, 161]: 3 cells, 0.380 cm³ deficit, no 3x3, 0 hulls.
- #8 at [102, 43]: 4375 cells, 1026.310 cm³ deficit, accepted, 1 hulls.
- #9 at [147, 152]: 17 cells, 1.791 cm³ deficit, accepted, 1 hulls.
- #10 at [171, 167]: 6 cells, 0.959 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 3 hulls; skipped 20 without a hit and 9 with d>80 mm. Before {'missing': 20, 'short_cells': 8881, 'max_short_mm': 157.8016, 'phantom_cells': 18, 'max_phantom_mm': 24.5418}; after {'missing': 18, 'short_cells': 0, 'max_short_mm': 3.4, 'phantom_cells': 18, 'max_phantom_mm': 24.5418}.

- #1 at [40, 113]: 8853 cells, 2577.410 cm³ deficit, accepted, 3 hulls.
- #2 at [103, 171]: 19 cells, 2.364 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 25 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
