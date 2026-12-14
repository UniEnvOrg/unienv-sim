# ABO B07BWM2CTH: amazon brand – rivet revolve modern upholstered sofa with reversible sectional chaise, linen

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

45 bounded convex pieces. Connected components subdivided by 26 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed grid had 8/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 45 unchanged existing pieces + 19 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 10/19 patches, 17 hulls; skipped 41 without a hit and 68 with d>80 mm. Before {'missing': 41, 'short_cells': 22926, 'max_short_mm': 159.6018, 'phantom_cells': 8, 'max_phantom_mm': 8.1901}; after {'missing': 40, 'short_cells': 621, 'max_short_mm': 159.6018, 'phantom_cells': 8, 'max_phantom_mm': 8.1901}.

- #1 at [79, 27]: 2 cells, 0.213 cm³ deficit, no 3x3, 0 hulls.
- #2 at [79, 31]: 2256 cells, 408.369 cm³ deficit, accepted, 1 hulls.
- #3 at [79, 135]: 797 cells, 290.393 cm³ deficit, accepted, 5 hulls.
- #4 at [79, 148]: 2 cells, 0.208 cm³ deficit, no 3x3, 0 hulls.
- #5 at [79, 152]: 2290 cells, 414.666 cm³ deficit, accepted, 1 hulls.
- #6 at [79, 158]: 1476 cells, 398.804 cm³ deficit, accepted, 4 hulls.
- #7 at [79, 267]: 8927 cells, 1788.163 cm³ deficit, accepted, 1 hulls.
- #8 at [97, 32]: 1745 cells, 223.647 cm³ deficit, accepted, 1 hulls.
- #9 at [98, 152]: 1763 cells, 226.200 cm³ deficit, accepted, 1 hulls.
- #10 at [105, 128]: 241 cells, 28.221 cm³ deficit, remaining budget, 0 hulls.
- #11 at [105, 251]: 236 cells, 27.850 cm³ deficit, remaining budget, 0 hulls.
- #12 at [139, 89]: 1104 cells, 137.554 cm³ deficit, accepted, 1 hulls.
- #13 at [139, 210]: 1129 cells, 140.480 cm³ deficit, accepted, 1 hulls.
- #14 at [153, 26]: 75 cells, 8.578 cm³ deficit, remaining budget, 0 hulls.
- #15 at [176, 37]: 806 cells, 187.717 cm³ deficit, accepted, 1 hulls.
- #16 at [185, 146]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #17 at [305, 400]: 2 cells, 0.218 cm³ deficit, no 3x3, 0 hulls.
- #18 at [307, 399]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #19 at [313, 395]: 5 cells, 1.343 cm³ deficit, no 3x3, 0 hulls.
back: 2/2 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6225, 'max_short_mm': 31.5563, 'phantom_cells': 0, 'max_phantom_mm': 3.7803}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9955, 'phantom_cells': 63, 'max_phantom_mm': 6.1807}.

- #1 at [145, 101]: 5689 cells, 994.967 cm³ deficit, accepted, 1 hulls.
- #2 at [167, 108]: 536 cells, 69.484 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 64 convex hulls including 19 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
