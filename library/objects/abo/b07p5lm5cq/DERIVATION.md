# ABO B07P5LM5CQ: amazon brand – rivet emerly modern sofa chaise, steel grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

21 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are checked against the original scan before release.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed grid had 8/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 21 unchanged existing pieces + 33 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 14/17 patches, 30 hulls; skipped 16 without a hit and 17 with d>80 mm. Before {'missing': 16, 'short_cells': 35413, 'max_short_mm': 220.3152, 'phantom_cells': 2294, 'max_phantom_mm': 36.7011}; after {'missing': 15, 'short_cells': 90, 'max_short_mm': 219.6651, 'phantom_cells': 2471, 'max_phantom_mm': 36.7011}.

- #1 at [81, 34]: 859 cells, 259.898 cm³ deficit, accepted, 9 hulls.
- #2 at [81, 56]: 1094 cells, 163.421 cm³ deficit, accepted, 1 hulls.
- #3 at [81, 85]: 200 cells, 25.345 cm³ deficit, accepted, 1 hulls.
- #4 at [81, 170]: 1338 cells, 264.345 cm³ deficit, accepted, 3 hulls.
- #5 at [81, 195]: 1095 cells, 163.545 cm³ deficit, accepted, 1 hulls.
- #6 at [81, 224]: 197 cells, 24.963 cm³ deficit, accepted, 1 hulls.
- #7 at [81, 308]: 79 cells, 11.589 cm³ deficit, no 3x3, 0 hulls.
- #8 at [81, 310]: 483 cells, 225.450 cm³ deficit, accepted, 3 hulls.
- #9 at [81, 316]: 1144 cells, 167.741 cm³ deficit, accepted, 1 hulls.
- #10 at [81, 323]: 19672 cells, 3792.470 cm³ deficit, accepted, 2 hulls.
- #11 at [88, 146]: 1090 cells, 178.810 cm³ deficit, accepted, 1 hulls.
- #12 at [88, 285]: 1007 cells, 162.894 cm³ deficit, accepted, 1 hulls.
- #13 at [139, 56]: 2258 cells, 411.389 cm³ deficit, accepted, 1 hulls.
- #14 at [139, 194]: 2255 cells, 410.594 cm³ deficit, accepted, 1 hulls.
- #15 at [178, 181]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #16 at [180, 449]: 2623 cells, 1040.671 cm³ deficit, accepted, 4 hulls.
- #17 at [316, 314]: 1 cells, 0.282 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6655, 'max_short_mm': 30.6494, 'phantom_cells': 72, 'max_phantom_mm': 7.5}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 8.2555, 'phantom_cells': 74, 'max_phantom_mm': 7.5}.

- #1 at [317, 110]: 6602 cells, 1471.350 cm³ deficit, accepted, 2 hulls.
- #2 at [450, 110]: 52 cells, 11.232 cm³ deficit, accepted, 1 hulls.
- #3 at [456, 169]: 1 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 54 convex hulls including 33 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
