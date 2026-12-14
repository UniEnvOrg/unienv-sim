# ABO B07VNLBJM2: amazon brand - movian ribe - divano a 2 posti, grigio/blu

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

29 bounded convex pieces. Connected components subdivided by 16 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 29 unchanged existing pieces + 18 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/7 patches, 15 hulls; skipped 0 without a hit and 158 with d>80 mm. Before {'missing': 0, 'short_cells': 20638, 'max_short_mm': 245.2742, 'phantom_cells': 109, 'max_phantom_mm': 27.4269}; after {'missing': 0, 'short_cells': 5570, 'max_short_mm': 245.2742, 'phantom_cells': 109, 'max_phantom_mm': 27.4269}.

- #1 at [63, 37]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #2 at [64, 38]: 2 cells, 2.014 cm³ deficit, no 3x3, 0 hulls.
- #3 at [64, 61]: 15014 cells, 3085.677 cm³ deficit, accepted, 15 hulls.
- #4 at [68, 40]: 5454 cells, 1339.377 cm³ deficit, no feasible cut, 0 hulls.
- #5 at [68, 166]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #6 at [69, 164]: 2 cells, 0.252 cm³ deficit, no 3x3, 0 hulls.
- #7 at [171, 167]: 6 cells, 0.921 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 3 hulls; skipped 18 without a hit and 9 with d>80 mm. Before {'missing': 18, 'short_cells': 7874, 'max_short_mm': 172.4676, 'phantom_cells': 18, 'max_phantom_mm': 70.9248}; after {'missing': 17, 'short_cells': 0, 'max_short_mm': 3.8841, 'phantom_cells': 18, 'max_phantom_mm': 70.9248}.

- #1 at [40, 112]: 7865 cells, 2299.362 cm³ deficit, accepted, 3 hulls.


## Release checks

Final proxy: 47 convex hulls including 18 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
