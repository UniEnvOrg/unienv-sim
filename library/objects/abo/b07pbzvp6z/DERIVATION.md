# ABO B07PBZVP6Z: amazon brand – stone & beam kristin mid-century wood-framed sleeper sofa, navy

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 23 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/1 patches, 15 hulls; skipped 0 without a hit and 7 with d>80 mm. Before {'missing': 0, 'short_cells': 27489, 'max_short_mm': 172.2771, 'phantom_cells': 0, 'max_phantom_mm': 0.3013}; after {'missing': 0, 'short_cells': 6, 'max_short_mm': 172.2771, 'phantom_cells': 0, 'max_phantom_mm': 3.6536}.

- #1 at [56, 41]: 27482 cells, 4909.413 cm³ deficit, accepted, 15 hulls.
back: 1/9 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 11483, 'max_short_mm': 51.4858, 'phantom_cells': 278, 'max_phantom_mm': 28.6462}; after {'missing': 0, 'short_cells': 5469, 'max_short_mm': 51.4858, 'phantom_cells': 278, 'max_phantom_mm': 28.6462}.

- #1 at [38, 141]: 6014 cells, 1118.410 cm³ deficit, accepted, 1 hulls.
- #2 at [167, 200]: 18 cells, 2.144 cm³ deficit, no 3x3, 0 hulls.
- #3 at [183, 122]: 439 cells, 70.702 cm³ deficit, remaining budget, 0 hulls.
- #4 at [192, 122]: 139 cells, 117.472 cm³ deficit, no 3x3, 0 hulls.
- #5 at [195, 122]: 273 cells, 38.942 cm³ deficit, remaining budget, 0 hulls.
- #6 at [196, 199]: 2 cells, 0.248 cm³ deficit, no 3x3, 0 hulls.
- #7 at [199, 196]: 206 cells, 35.025 cm³ deficit, remaining budget, 0 hulls.
- #8 at [205, 141]: 4383 cells, 724.985 cm³ deficit, remaining budget, 0 hulls.
- #9 at [210, 146]: 9 cells, 0.927 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
