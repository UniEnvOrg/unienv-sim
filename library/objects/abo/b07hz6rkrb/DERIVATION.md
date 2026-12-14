# ABO B07HZ6RKRB: amazon brand – rivet goodwin modern sectional sofa, charcoal grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed grid had 8/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/10 patches, 5 hulls; skipped 17 without a hit and 319 with d>80 mm. Before {'missing': 17, 'short_cells': 15260, 'max_short_mm': 170.9698, 'phantom_cells': 364, 'max_phantom_mm': 29.1382}; after {'missing': 17, 'short_cells': 10174, 'max_short_mm': 170.9698, 'phantom_cells': 364, 'max_phantom_mm': 29.1382}.

- #1 at [75, 0]: 9089 cells, 1534.122 cm³ deficit, remaining budget, 0 hulls.
- #2 at [75, 209]: 3898 cells, 898.965 cm³ deficit, accepted, 2 hulls.
- #3 at [75, 294]: 558 cells, 218.205 cm³ deficit, accepted, 2 hulls.
- #4 at [141, 25]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.
- #5 at [145, 23]: 8 cells, 2.147 cm³ deficit, no 3x3, 0 hulls.
- #6 at [152, 435]: 630 cells, 204.699 cm³ deficit, accepted, 1 hulls.
- #7 at [167, 169]: 11 cells, 1.130 cm³ deficit, no 3x3, 0 hulls.
- #8 at [177, 141]: 9 cells, 0.994 cm³ deficit, no 3x3, 0 hulls.
- #9 at [264, 443]: 33 cells, 7.639 cm³ deficit, no 3x3, 0 hulls.
- #10 at [289, 301]: 704 cells, 139.882 cm³ deficit, remaining budget, 0 hulls.
back: 1/4 patches, 10 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 8075, 'max_short_mm': 35.9102, 'phantom_cells': 114, 'max_phantom_mm': 7.3507}; after {'missing': 0, 'short_cells': 51, 'max_short_mm': 35.9102, 'phantom_cells': 119, 'max_phantom_mm': 7.3507}.

- #1 at [157, 133]: 6 cells, 0.739 cm³ deficit, no 3x3, 0 hulls.
- #2 at [157, 113]: 8024 cells, 2802.482 cm³ deficit, accepted, 10 hulls.
- #3 at [291, 113]: 42 cells, 8.323 cm³ deficit, no 3x3, 0 hulls.
- #4 at [292, 180]: 3 cells, 2.668 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 63 convex hulls including 15 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
