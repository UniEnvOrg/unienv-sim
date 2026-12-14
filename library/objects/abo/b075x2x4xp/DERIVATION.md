# ABO B075X2X4XP: amazon brand – stone & beam charles classic oversized leather loveseat, sod

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 32 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/4 patches, 6 hulls; skipped 0 without a hit and 298 with d>80 mm. Before {'missing': 0, 'short_cells': 19589, 'max_short_mm': 243.1367, 'phantom_cells': 148, 'max_phantom_mm': 8.3967}; after {'missing': 0, 'short_cells': 262, 'max_short_mm': 243.1367, 'phantom_cells': 148, 'max_phantom_mm': 8.3967}.

- #1 at [70, 38]: 19283 cells, 5075.119 cm³ deficit, accepted, 6 hulls.
- #2 at [88, 37]: 5 cells, 0.616 cm³ deficit, no 3x3, 0 hulls.
- #3 at [185, 44]: 2 cells, 0.205 cm³ deficit, no 3x3, 0 hulls.
- #4 at [185, 166]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4736, 'max_short_mm': 23.7835, 'phantom_cells': 195, 'max_phantom_mm': 17.2314}; after {'missing': 0, 'short_cells': 3, 'max_short_mm': 23.7835, 'phantom_cells': 195, 'max_phantom_mm': 17.2314}.

- #1 at [22, 122]: 4733 cells, 1405.536 cm³ deficit, accepted, 1 hulls.
- #2 at [160, 118]: 3 cells, 1.743 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 39 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Language: dark brown leather loveseat. Base-colour atlas and paired OVRTX / MuJoCo GL visual review of the scan. The marketing colour is retained in source provenance only. Original annotation: amazon brand – stone & beam charles classic oversized leather loveseat, sod.
