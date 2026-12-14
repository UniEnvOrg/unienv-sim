# ABO B07K8V2JRF: amazon brand - movian djuran 3-seater upholstered l-shaped corner sofa with right side chaise, stain-resistant polyester, steel grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Seat height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed grid had 14/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 30 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 14/22 patches, 18 hulls; skipped 0 without a hit and 138 with d>80 mm. Before {'missing': 0, 'short_cells': 22844, 'max_short_mm': 226.707, 'phantom_cells': 552, 'max_phantom_mm': 22.7465}; after {'missing': 0, 'short_cells': 188, 'max_short_mm': 226.707, 'phantom_cells': 816, 'max_phantom_mm': 25.0119}.

- #1 at [79, 43]: 1105 cells, 260.433 cm³ deficit, accepted, 3 hulls.
- #2 at [79, 72]: 1603 cells, 240.167 cm³ deficit, accepted, 1 hulls.
- #3 at [79, 154]: 1061 cells, 264.953 cm³ deficit, accepted, 2 hulls.
- #4 at [79, 170]: 1112 cells, 205.446 cm³ deficit, accepted, 1 hulls.
- #5 at [79, 201]: 3439 cells, 695.625 cm³ deficit, accepted, 2 hulls.
- #6 at [134, 194]: 1796 cells, 221.447 cm³ deficit, accepted, 1 hulls.
- #7 at [136, 65]: 20 cells, 2.042 cm³ deficit, accepted, 1 hulls.
- #8 at [141, 193]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #9 at [144, 331]: 6551 cells, 934.098 cm³ deficit, accepted, 1 hulls.
- #10 at [144, 407]: 9 cells, 6.031 cm³ deficit, no 3x3, 0 hulls.
- #11 at [163, 48]: 17 cells, 1.781 cm³ deficit, no 3x3, 0 hulls.
- #12 at [175, 208]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #13 at [176, 261]: 30 cells, 3.216 cm³ deficit, no 3x3, 0 hulls.
- #14 at [177, 93]: 239 cells, 27.254 cm³ deficit, accepted, 1 hulls.
- #15 at [177, 222]: 17 cells, 1.751 cm³ deficit, no 3x3, 0 hulls.
- #16 at [178, 55]: 31 cells, 3.426 cm³ deficit, no 3x3, 0 hulls.
- #17 at [178, 181]: 31 cells, 3.208 cm³ deficit, no 3x3, 0 hulls.
- #18 at [200, 319]: 2021 cells, 235.121 cm³ deficit, accepted, 1 hulls.
- #19 at [213, 292]: 176 cells, 33.518 cm³ deficit, accepted, 1 hulls.
- #20 at [260, 326]: 2010 cells, 258.086 cm³ deficit, accepted, 1 hulls.
- #21 at [261, 391]: 131 cells, 13.789 cm³ deficit, accepted, 1 hulls.
- #22 at [301, 306]: 1305 cells, 253.848 cm³ deficit, accepted, 1 hulls.
back: 2/4 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5720, 'max_short_mm': 17.2477, 'phantom_cells': 168, 'max_phantom_mm': 27.9081}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 6.5797, 'phantom_cells': 200, 'max_phantom_mm': 27.9081}.

- #1 at [40, 112]: 5640 cells, 1153.837 cm³ deficit, accepted, 2 hulls.
- #2 at [132, 169]: 10 cells, 1.112 cm³ deficit, no 3x3, 0 hulls.
- #3 at [158, 170]: 4 cells, 0.573 cm³ deficit, no 3x3, 0 hulls.
- #4 at [160, 115]: 66 cells, 9.895 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 51 convex hulls including 21 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
