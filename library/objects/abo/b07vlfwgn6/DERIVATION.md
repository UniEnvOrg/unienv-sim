# ABO B07VLFWGN6: amazon brand - movian morat - divano a 2 posti, tessuto color sabbia

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 12 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/20 patches, 5 hulls; skipped 0 without a hit and 32 with d>80 mm. Before {'missing': 0, 'short_cells': 4449, 'max_short_mm': 151.2072, 'phantom_cells': 0, 'max_phantom_mm': 0.1886}; after {'missing': 0, 'short_cells': 330, 'max_short_mm': 151.2049, 'phantom_cells': 0, 'max_phantom_mm': 3.0683}.

- #1 at [60, 35]: 40 cells, 7.401 cm³ deficit, no 3x3, 0 hulls.
- #2 at [61, 151]: 732 cells, 262.598 cm³ deficit, accepted, 2 hulls.
- #3 at [62, 38]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
- #4 at [62, 150]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #5 at [62, 158]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #6 at [62, 270]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #7 at [63, 39]: 2 cells, 0.268 cm³ deficit, no 3x3, 0 hulls.
- #8 at [63, 148]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #9 at [63, 267]: 3 cells, 0.331 cm³ deficit, no 3x3, 0 hulls.
- #10 at [66, 123]: 9 cells, 0.929 cm³ deficit, no 3x3, 0 hulls.
- #11 at [66, 243]: 24 cells, 2.680 cm³ deficit, no 3x3, 0 hulls.
- #12 at [69, 272]: 42 cells, 4.929 cm³ deficit, no 3x3, 0 hulls.
- #13 at [98, 161]: 1902 cells, 303.808 cm³ deficit, accepted, 1 hulls.
- #14 at [103, 42]: 1431 cells, 207.336 cm³ deficit, accepted, 1 hulls.
- #15 at [104, 40]: 44 cells, 4.465 cm³ deficit, accepted, 1 hulls.
- #16 at [169, 34]: 3 cells, 1.363 cm³ deficit, no 3x3, 0 hulls.
- #17 at [169, 273]: 3 cells, 2.595 cm³ deficit, no 3x3, 0 hulls.
- #18 at [173, 35]: 8 cells, 1.661 cm³ deficit, no 3x3, 0 hulls.
- #19 at [174, 190]: 115 cells, 28.395 cm³ deficit, no 3x3, 0 hulls.
- #20 at [175, 97]: 53 cells, 7.913 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2958, 'max_short_mm': 18.9039, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 5.7525, 'phantom_cells': 0, 'max_phantom_mm': 0.9401}.

- #1 at [36, 99]: 2954 cells, 608.402 cm³ deficit, accepted, 1 hulls.
- #2 at [152, 98]: 4 cells, 0.548 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 18 convex hulls including 6 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

seat_fill_02 closes the narrow cushion seam: the 12 mm radius sphere contact agrees with the visual within 3.1 mm along the centre grid row.
