# ABO B07B4D8F4R: amazon brand – rivet kaden mid-century modern adjustable headrest loveseat sofa, light grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

18 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are checked against the original scan before release.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 18 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/19 patches, 6 hulls; skipped 0 without a hit and 142 with d>80 mm. Before {'missing': 0, 'short_cells': 21064, 'max_short_mm': 173.1863, 'phantom_cells': 0, 'max_phantom_mm': 0.313}; after {'missing': 0, 'short_cells': 178, 'max_short_mm': 173.1863, 'phantom_cells': 0, 'max_phantom_mm': 3.5201}.

- #1 at [59, 153]: 2 cells, 2.751 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 30]: 8 cells, 1.684 cm³ deficit, no 3x3, 0 hulls.
- #3 at [66, 277]: 1 cells, 0.180 cm³ deficit, no 3x3, 0 hulls.
- #4 at [67, 151]: 1 cells, 0.663 cm³ deficit, no 3x3, 0 hulls.
- #5 at [67, 155]: 10 cells, 10.155 cm³ deficit, no 3x3, 0 hulls.
- #6 at [67, 276]: 1 cells, 0.143 cm³ deficit, no 3x3, 0 hulls.
- #7 at [68, 31]: 11408 cells, 2295.160 cm³ deficit, accepted, 4 hulls.
- #8 at [68, 275]: 1 cells, 0.155 cm³ deficit, no 3x3, 0 hulls.
- #9 at [69, 147]: 1 cells, 0.148 cm³ deficit, no 3x3, 0 hulls.
- #10 at [69, 160]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
- #11 at [69, 164]: 9469 cells, 1658.563 cm³ deficit, accepted, 2 hulls.
- #12 at [70, 36]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #13 at [70, 163]: 1 cells, 0.192 cm³ deficit, no 3x3, 0 hulls.
- #14 at [71, 37]: 5 cells, 0.799 cm³ deficit, no 3x3, 0 hulls.
- #15 at [71, 165]: 1 cells, 0.194 cm³ deficit, no 3x3, 0 hulls.
- #16 at [160, 278]: 2 cells, 0.213 cm³ deficit, no 3x3, 0 hulls.
- #17 at [171, 25]: 6 cells, 1.377 cm³ deficit, no 3x3, 0 hulls.
- #18 at [174, 282]: 2 cells, 0.315 cm³ deficit, no 3x3, 0 hulls.
- #19 at [176, 26]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 5 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 4773, 'max_short_mm': 40.8122, 'phantom_cells': 0, 'max_phantom_mm': 1.0461}; after {'missing': 1, 'short_cells': 10, 'max_short_mm': 17.825, 'phantom_cells': 0, 'max_phantom_mm': 1.8082}.

- #1 at [155, 133]: 3980 cells, 1106.324 cm³ deficit, accepted, 4 hulls.
- #2 at [158, 183]: 1 cells, 0.383 cm³ deficit, no 3x3, 0 hulls.
- #3 at [160, 184]: 1 cells, 0.247 cm³ deficit, no 3x3, 0 hulls.
- #4 at [164, 133]: 783 cells, 110.685 cm³ deficit, accepted, 1 hulls.
- #5 at [278, 131]: 8 cells, 1.560 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 29 convex hulls including 11 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
