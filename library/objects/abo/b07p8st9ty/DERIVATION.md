# ABO B07P8ST9TY: amazon brand – stone & beam charles classic oversized upholstered sofa, dove

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 15 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 11 → 11. Baseline covered scan area 18.3922696 of 18.3922696 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x4r6ct`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 12/47 patches, 13 hulls; skipped 0 without a hit and 139 with d>80 mm. Before {'missing': 0, 'short_cells': 18986, 'max_short_mm': 357.2086, 'phantom_cells': 80, 'max_phantom_mm': 451.4825}; after {'missing': 0, 'short_cells': 962, 'max_short_mm': 357.2086, 'phantom_cells': 87, 'max_phantom_mm': 451.4825}.

- #1 at [65, 309]: 1 cells, 0.321 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 310]: 1 cells, 0.319 cm³ deficit, no 3x3, 0 hulls.
- #3 at [67, 302]: 2 cells, 1.324 cm³ deficit, no 3x3, 0 hulls.
- #4 at [67, 311]: 1 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #5 at [68, 167]: 1 cells, 0.522 cm³ deficit, no 3x3, 0 hulls.
- #6 at [68, 312]: 1 cells, 0.261 cm³ deficit, no 3x3, 0 hulls.
- #7 at [70, 38]: 2 cells, 0.759 cm³ deficit, no 3x3, 0 hulls.
- #8 at [70, 170]: 1 cells, 0.150 cm³ deficit, no 3x3, 0 hulls.
- #9 at [70, 291]: 6 cells, 0.871 cm³ deficit, no 3x3, 0 hulls.
- #10 at [70, 431]: 1 cells, 0.214 cm³ deficit, no 3x3, 0 hulls.
- #11 at [71, 306]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #12 at [72, 41]: 2 cells, 0.294 cm³ deficit, no 3x3, 0 hulls.
- #13 at [72, 309]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #14 at [72, 428]: 2 cells, 0.292 cm³ deficit, no 3x3, 0 hulls.
- #15 at [73, 43]: 2 cells, 0.297 cm³ deficit, no 3x3, 0 hulls.
- #16 at [73, 177]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #17 at [73, 425]: 2 cells, 0.386 cm³ deficit, no 3x3, 0 hulls.
- #18 at [74, 305]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #19 at [74, 421]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #20 at [75, 46]: 7367 cells, 1522.405 cm³ deficit, accepted, 2 hulls.
- #21 at [75, 343]: 1618 cells, 286.314 cm³ deficit, accepted, 1 hulls.
- #22 at [75, 428]: 406 cells, 64.635 cm³ deficit, remaining budget, 0 hulls.
- #23 at [76, 325]: 8 cells, 0.882 cm³ deficit, no 3x3, 0 hulls.
- #24 at [78, 160]: 217 cells, 24.677 cm³ deficit, accepted, 1 hulls.
- #25 at [78, 221]: 1460 cells, 217.638 cm³ deficit, accepted, 1 hulls.
- #26 at [78, 298]: 21 cells, 2.235 cm³ deficit, no 3x3, 0 hulls.
- #27 at [79, 172]: 18 cells, 1.891 cm³ deficit, no 3x3, 0 hulls.
- #28 at [85, 307]: 459 cells, 63.511 cm³ deficit, accepted, 1 hulls.
- #29 at [94, 38]: 289 cells, 50.271 cm³ deficit, no feasible cut, 0 hulls.
- #30 at [100, 320]: 4332 cells, 614.983 cm³ deficit, accepted, 1 hulls.
- #31 at [106, 411]: 273 cells, 30.252 cm³ deficit, accepted, 1 hulls.
- #32 at [110, 141]: 637 cells, 78.845 cm³ deficit, accepted, 1 hulls.
- #33 at [114, 285]: 123 cells, 13.821 cm³ deficit, accepted, 1 hulls.
- #34 at [115, 181]: 901 cells, 113.841 cm³ deficit, accepted, 1 hulls.
- #35 at [138, 304]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #36 at [150, 274]: 8 cells, 0.806 cm³ deficit, no 3x3, 0 hulls.
- #37 at [156, 273]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #38 at [167, 167]: 11 cells, 1.355 cm³ deficit, no 3x3, 0 hulls.
- #39 at [171, 432]: 5 cells, 0.686 cm³ deficit, no 3x3, 0 hulls.
- #40 at [174, 66]: 509 cells, 72.716 cm³ deficit, accepted, 1 hulls.
- #41 at [175, 212]: 137 cells, 16.922 cm³ deficit, accepted, 1 hulls.
- #42 at [176, 178]: 8 cells, 0.832 cm³ deficit, no 3x3, 0 hulls.
- #43 at [177, 39]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #44 at [178, 303]: 1 cells, 0.832 cm³ deficit, no 3x3, 0 hulls.
- #45 at [183, 159]: 2 cells, 0.266 cm³ deficit, no 3x3, 0 hulls.
- #46 at [183, 291]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #47 at [184, 148]: 3 cells, 0.349 cm³ deficit, no 3x3, 0 hulls.
back: 3/12 patches, 3 hulls; skipped 7 without a hit and 20 with d>80 mm. Before {'missing': 7, 'short_cells': 4819, 'max_short_mm': 92.0689, 'phantom_cells': 2325, 'max_phantom_mm': 32.0834}; after {'missing': 7, 'short_cells': 90, 'max_short_mm': 92.0689, 'phantom_cells': 2337, 'max_phantom_mm': 32.0834}.

- #1 at [23, 151]: 1893 cells, 478.239 cm³ deficit, accepted, 1 hulls.
- #2 at [138, 182]: 4 cells, 0.410 cm³ deficit, no 3x3, 0 hulls.
- #3 at [156, 133]: 5 cells, 0.504 cm³ deficit, no 3x3, 0 hulls.
- #4 at [158, 137]: 3 cells, 0.310 cm³ deficit, no 3x3, 0 hulls.
- #5 at [165, 172]: 9 cells, 1.610 cm³ deficit, no 3x3, 0 hulls.
- #6 at [169, 143]: 1913 cells, 534.774 cm³ deficit, accepted, 1 hulls.
- #7 at [308, 175]: 20 cells, 2.420 cm³ deficit, remaining budget, 0 hulls.
- #8 at [312, 130]: 22 cells, 2.734 cm³ deficit, remaining budget, 0 hulls.
- #9 at [316, 176]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #10 at [317, 156]: 923 cells, 234.617 cm³ deficit, accepted, 1 hulls.
- #11 at [406, 167]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #12 at [418, 184]: 5 cells, 0.589 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
