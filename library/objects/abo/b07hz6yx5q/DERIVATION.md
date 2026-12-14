# ABO B07HZ6YX5Q: amazon brand – stone & beam bagley sectional component, left-facing sofa, fabric, stone

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 17.0330139 of 17.0336766 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hyyf5yx`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/14 patches, 16 hulls; skipped 0 without a hit and 44 with d>80 mm. Before {'missing': 0, 'short_cells': 31444, 'max_short_mm': 137.5008, 'phantom_cells': 0, 'max_phantom_mm': 1.5943}; after {'missing': 0, 'short_cells': 12096, 'max_short_mm': 135.9642, 'phantom_cells': 30, 'max_phantom_mm': 5.4666}.

- #1 at [72, 267]: 2 cells, 2.118 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 34]: 10160 cells, 2102.007 cm³ deficit, remaining budget, 0 hulls.
- #3 at [75, 165]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #4 at [76, 166]: 5 cells, 0.642 cm³ deficit, no 3x3, 0 hulls.
- #5 at [76, 242]: 13679 cells, 3333.443 cm³ deficit, accepted, 15 hulls.
- #6 at [77, 98]: 288 cells, 35.642 cm³ deficit, remaining budget, 0 hulls.
- #7 at [77, 171]: 2 cells, 0.266 cm³ deficit, no 3x3, 0 hulls.
- #8 at [77, 176]: 1621 cells, 330.521 cm³ deficit, remaining budget, 0 hulls.
- #9 at [104, 156]: 5635 cells, 998.823 cm³ deficit, accepted, 1 hulls.
- #10 at [196, 31]: 2 cells, 1.718 cm³ deficit, no 3x3, 0 hulls.
- #11 at [199, 36]: 1 cells, 0.156 cm³ deficit, no 3x3, 0 hulls.
- #12 at [199, 147]: 1 cells, 1.015 cm³ deficit, no 3x3, 0 hulls.
- #13 at [199, 150]: 1 cells, 0.137 cm³ deficit, no 3x3, 0 hulls.
- #14 at [202, 158]: 2 cells, 0.782 cm³ deficit, no 3x3, 0 hulls.
back: 0/4 patches, 0 hulls; skipped 5 without a hit and 11 with d>80 mm. Before {'missing': 5, 'short_cells': 11972, 'max_short_mm': 143.5886, 'phantom_cells': 3, 'max_phantom_mm': 223.2973}; after {'missing': 5, 'short_cells': 11972, 'max_short_mm': 143.5886, 'phantom_cells': 3, 'max_phantom_mm': 223.2973}.

- #1 at [31, 119]: 7613 cells, 2189.877 cm³ deficit, remaining budget, 0 hulls.
- #2 at [148, 120]: 6 cells, 1.455 cm³ deficit, no 3x3, 0 hulls.
- #3 at [270, 153]: 12 cells, 11.448 cm³ deficit, no 3x3, 0 hulls.
- #4 at [271, 125]: 4330 cells, 1607.693 cm³ deficit, remaining budget, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
