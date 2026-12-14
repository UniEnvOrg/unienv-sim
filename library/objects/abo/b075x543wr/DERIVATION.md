# ABO B075X543WR: amazon brand – stone & beam cameron classic oversized arm chair, indigo

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are checked against the original scan before release.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 23 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/17 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 7507, 'max_short_mm': 59.6754, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 7507, 'max_short_mm': 59.6754, 'phantom_cells': 0, 'max_phantom_mm': 0}.

- #1 at [73, 37]: 1 cells, 0.495 cm³ deficit, no 3x3, 0 hulls.
- #2 at [73, 118]: 1 cells, 0.238 cm³ deficit, no 3x3, 0 hulls.
- #3 at [76, 4]: 7477 cells, 1700.550 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [80, 34]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.
- #5 at [81, 121]: 5 cells, 1.141 cm³ deficit, no 3x3, 0 hulls.
- #6 at [84, 34]: 4 cells, 0.840 cm³ deficit, no 3x3, 0 hulls.
- #7 at [93, 122]: 1 cells, 0.259 cm³ deficit, no 3x3, 0 hulls.
- #8 at [137, 2]: 1 cells, 0.216 cm³ deficit, no 3x3, 0 hulls.
- #9 at [138, 153]: 1 cells, 0.485 cm³ deficit, no 3x3, 0 hulls.
- #10 at [139, 3]: 2 cells, 0.324 cm³ deficit, no 3x3, 0 hulls.
- #11 at [139, 151]: 2 cells, 1.357 cm³ deficit, no 3x3, 0 hulls.
- #12 at [140, 6]: 3 cells, 0.784 cm³ deficit, no 3x3, 0 hulls.
- #13 at [140, 11]: 1 cells, 0.666 cm³ deficit, no 3x3, 0 hulls.
- #14 at [140, 144]: 1 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.
- #15 at [140, 147]: 4 cells, 2.850 cm³ deficit, no 3x3, 0 hulls.
- #16 at [141, 9]: 1 cells, 0.588 cm³ deficit, no 3x3, 0 hulls.
- #17 at [141, 146]: 1 cells, 0.643 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6655, 'max_short_mm': 71.6359, 'phantom_cells': 0, 'max_phantom_mm': 2.2416}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9841, 'phantom_cells': 0, 'max_phantom_mm': 2.7259}.

- #1 at [6, 119]: 6653 cells, 1917.375 cm³ deficit, accepted, 6 hulls.
- #2 at [46, 131]: 2 cells, 0.200 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 29 convex hulls including 6 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
