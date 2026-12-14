# ABO B07P8SRVPN: amazon brand – rivet revolve modern upholstered loveseat sofa, heritage green

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

16 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are checked against the original scan before release.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 16 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/21 patches, 8 hulls; skipped 18 without a hit and 267 with d>80 mm. Before {'missing': 18, 'short_cells': 7155, 'max_short_mm': 165.9563, 'phantom_cells': 1, 'max_phantom_mm': 8.0962}; after {'missing': 18, 'short_cells': 307, 'max_short_mm': 165.9563, 'phantom_cells': 3, 'max_phantom_mm': 8.0962}.

- #1 at [69, 106]: 1830 cells, 359.576 cm³ deficit, accepted, 1 hulls.
- #2 at [70, 146]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 148]: 7 cells, 0.945 cm³ deficit, no 3x3, 0 hulls.
- #4 at [71, 225]: 1584 cells, 221.764 cm³ deficit, accepted, 1 hulls.
- #5 at [72, 29]: 5 cells, 0.651 cm³ deficit, no 3x3, 0 hulls.
- #6 at [72, 145]: 1 cells, 0.272 cm³ deficit, no 3x3, 0 hulls.
- #7 at [73, 26]: 299 cells, 105.061 cm³ deficit, accepted, 1 hulls.
- #8 at [73, 144]: 379 cells, 181.572 cm³ deficit, accepted, 1 hulls.
- #9 at [114, 35]: 971 cells, 112.904 cm³ deficit, accepted, 1 hulls.
- #10 at [114, 154]: 974 cells, 113.201 cm³ deficit, accepted, 1 hulls.
- #11 at [155, 258]: 15 cells, 12.771 cm³ deficit, no 3x3, 0 hulls.
- #12 at [163, 32]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #13 at [163, 151]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #14 at [166, 29]: 3 cells, 1.186 cm³ deficit, no 3x3, 0 hulls.
- #15 at [169, 44]: 406 cells, 141.270 cm³ deficit, accepted, 1 hulls.
- #16 at [169, 163]: 405 cells, 140.846 cm³ deficit, accepted, 1 hulls.
- #17 at [170, 32]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #18 at [170, 151]: 2 cells, 0.205 cm³ deficit, no 3x3, 0 hulls.
- #19 at [170, 257]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #20 at [171, 34]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #21 at [171, 153]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3376, 'max_short_mm': 24.7862, 'phantom_cells': 0, 'max_phantom_mm': 1.2462}; after {'missing': 0, 'short_cells': 61, 'max_short_mm': 24.7862, 'phantom_cells': 0, 'max_phantom_mm': 1.2462}.

- #1 at [24, 137]: 46 cells, 17.640 cm³ deficit, no 3x3, 0 hulls.
- #2 at [28, 118]: 3315 cells, 880.215 cm³ deficit, accepted, 2 hulls.
- #3 at [142, 106]: 15 cells, 1.752 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 26 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
