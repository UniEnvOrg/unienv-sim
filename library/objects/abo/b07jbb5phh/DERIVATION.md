# ABO B07JBB5PHH: amazon brand – rivet thomas modern leather sofa couch, caramel

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

8 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 8 → 8 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 12.3789608 of 12.3789608 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07jd47npd`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 8 unchanged existing pieces + 20 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 11/12 patches, 14 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 20893, 'max_short_mm': 27.0875, 'phantom_cells': 2280, 'max_phantom_mm': 12.7585}; after {'missing': 0, 'short_cells': 23, 'max_short_mm': 4.3405, 'phantom_cells': 2280, 'max_phantom_mm': 12.7585}.

- #1 at [79, 80]: 260 cells, 31.879 cm³ deficit, accepted, 1 hulls.
- #2 at [79, 359]: 5516 cells, 1275.665 cm³ deficit, accepted, 2 hulls.
- #3 at [95, 314]: 1003 cells, 161.829 cm³ deficit, accepted, 1 hulls.
- #4 at [96, 66]: 8256 cells, 1379.900 cm³ deficit, accepted, 3 hulls.
- #5 at [98, 269]: 589 cells, 81.355 cm³ deficit, accepted, 1 hulls.
- #6 at [102, 226]: 191 cells, 22.096 cm³ deficit, accepted, 1 hulls.
- #7 at [139, 227]: 71 cells, 7.492 cm³ deficit, accepted, 1 hulls.
- #8 at [155, 216]: 1324 cells, 198.346 cm³ deficit, accepted, 1 hulls.
- #9 at [155, 266]: 1237 cells, 184.701 cm³ deficit, accepted, 1 hulls.
- #10 at [155, 315]: 1218 cells, 182.083 cm³ deficit, accepted, 1 hulls.
- #11 at [155, 364]: 1216 cells, 181.208 cm³ deficit, accepted, 1 hulls.
- #12 at [211, 121]: 12 cells, 1.262 cm³ deficit, no 3x3, 0 hulls.
back: 6/8 patches, 6 hulls; skipped 5 without a hit and 6 with d>80 mm. Before {'missing': 5, 'short_cells': 4822, 'max_short_mm': 109.0853, 'phantom_cells': 4038, 'max_phantom_mm': 12.5027}; after {'missing': 5, 'short_cells': 47, 'max_short_mm': 109.0853, 'phantom_cells': 4038, 'max_phantom_mm': 12.5027}.

- #1 at [117, 104]: 719 cells, 125.563 cm³ deficit, accepted, 1 hulls.
- #2 at [165, 104]: 706 cells, 119.920 cm³ deficit, accepted, 1 hulls.
- #3 at [215, 102]: 730 cells, 118.384 cm³ deficit, accepted, 1 hulls.
- #4 at [264, 100]: 790 cells, 126.901 cm³ deficit, accepted, 1 hulls.
- #5 at [314, 99]: 865 cells, 147.102 cm³ deficit, accepted, 1 hulls.
- #6 at [360, 97]: 965 cells, 182.535 cm³ deficit, accepted, 1 hulls.
- #7 at [429, 139]: 3 cells, 1.069 cm³ deficit, no 3x3, 0 hulls.
- #8 at [434, 134]: 38 cells, 38.778 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 28 convex hulls including 20 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
