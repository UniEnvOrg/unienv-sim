# ABO B07DBGPHG8: amazon brand – ravenna home dunford casual rolled arm loveseat sofa, dark grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 19 → 19 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 12.8716994 of 12.8716994 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07dbdz56d`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 19 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/20 patches, 4 hulls; skipped 0 without a hit and 133 with d>80 mm. Before {'missing': 0, 'short_cells': 2434, 'max_short_mm': 155.6515, 'phantom_cells': 0, 'max_phantom_mm': 2.3664}; after {'missing': 0, 'short_cells': 139, 'max_short_mm': 155.6515, 'phantom_cells': 0, 'max_phantom_mm': 3.6041}.

- #1 at [63, 192]: 2 cells, 2.716 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 187]: 389 cells, 63.605 cm³ deficit, accepted, 1 hulls.
- #3 at [66, 352]: 31 cells, 4.062 cm³ deficit, no 3x3, 0 hulls.
- #4 at [69, 196]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #5 at [70, 197]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #6 at [70, 351]: 1 cells, 0.148 cm³ deficit, no 3x3, 0 hulls.
- #7 at [71, 35]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #8 at [71, 198]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #9 at [72, 199]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #10 at [73, 200]: 2 cells, 0.250 cm³ deficit, no 3x3, 0 hulls.
- #11 at [74, 183]: 1 cells, 0.174 cm³ deficit, no 3x3, 0 hulls.
- #12 at [74, 202]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #13 at [75, 203]: 2 cells, 0.238 cm³ deficit, no 3x3, 0 hulls.
- #14 at [76, 205]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #15 at [118, 196]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #16 at [132, 35]: 8 cells, 0.802 cm³ deficit, no 3x3, 0 hulls.
- #17 at [155, 201]: 1047 cells, 510.408 cm³ deficit, accepted, 1 hulls.
- #18 at [156, 34]: 26 cells, 3.051 cm³ deficit, accepted, 1 hulls.
- #19 at [157, 39]: 783 cells, 468.325 cm³ deficit, accepted, 1 hulls.
- #20 at [157, 195]: 1 cells, 1.112 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1943, 'max_short_mm': 26.883, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 5.035, 'phantom_cells': 0, 'max_phantom_mm': 3.859}.

- #1 at [34, 139]: 1011 cells, 381.331 cm³ deficit, accepted, 1 hulls.
- #2 at [153, 104]: 921 cells, 397.049 cm³ deficit, accepted, 2 hulls.
- #3 at [156, 178]: 5 cells, 0.568 cm³ deficit, no 3x3, 0 hulls.
- #4 at [162, 180]: 3 cells, 0.309 cm³ deficit, no 3x3, 0 hulls.
- #5 at [166, 181]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #6 at [188, 186]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 26 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
