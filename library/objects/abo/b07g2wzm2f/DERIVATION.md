# ABO B07G2WZM2F: rossini just 3 seater

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

21 bounded convex pieces. Connected components subdivided by 3 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 21 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 9/15 patches, 11 hulls; skipped 1 without a hit and 176 with d>80 mm. Before {'missing': 1, 'short_cells': 8134, 'max_short_mm': 153.8096, 'phantom_cells': 133, 'max_phantom_mm': 76.2446}; after {'missing': 1, 'short_cells': 211, 'max_short_mm': 153.8096, 'phantom_cells': 133, 'max_phantom_mm': 76.2446}.

- #1 at [80, 33]: 3 cells, 0.319 cm³ deficit, no 3x3, 0 hulls.
- #2 at [80, 46]: 3031 cells, 632.791 cm³ deficit, accepted, 3 hulls.
- #3 at [81, 256]: 1656 cells, 221.521 cm³ deficit, accepted, 1 hulls.
- #4 at [82, 35]: 2 cells, 0.231 cm³ deficit, no 3x3, 0 hulls.
- #5 at [130, 32]: 3 cells, 1.595 cm³ deficit, no 3x3, 0 hulls.
- #6 at [131, 214]: 1791 cells, 211.865 cm³ deficit, accepted, 1 hulls.
- #7 at [162, 377]: 122 cells, 21.829 cm³ deficit, accepted, 1 hulls.
- #8 at [164, 4]: 48 cells, 5.780 cm³ deficit, accepted, 1 hulls.
- #9 at [168, 19]: 673 cells, 80.901 cm³ deficit, accepted, 1 hulls.
- #10 at [172, 3]: 50 cells, 15.174 cm³ deficit, accepted, 1 hulls.
- #11 at [187, 226]: 4 cells, 0.403 cm³ deficit, no 3x3, 0 hulls.
- #12 at [187, 263]: 379 cells, 77.785 cm³ deficit, accepted, 1 hulls.
- #13 at [189, 202]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #14 at [190, 102]: 154 cells, 21.220 cm³ deficit, accepted, 1 hulls.
- #15 at [191, 221]: 40 cells, 7.123 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6934, 'max_short_mm': 19.1406, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.8954, 'phantom_cells': 0, 'max_phantom_mm': 0.1088}.

- #1 at [195, 91]: 6934 cells, 2348.456 cm³ deficit, accepted, 3 hulls.


## Release checks

Final proxy: 35 convex hulls including 14 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
