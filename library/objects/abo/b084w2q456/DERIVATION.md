# ABO B084W2Q456: navy stool with a curved wing back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 1.9619476 of 1.9977624 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b084w2ddvt`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/25 patches, 15 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 1978, 'max_short_mm': 58.0868, 'phantom_cells': 888, 'max_phantom_mm': 58.7452}; after {'missing': 5, 'short_cells': 844, 'max_short_mm': 55.9041, 'phantom_cells': 894, 'max_phantom_mm': 58.7452}.

- #1 at [38, 76]: 734 cells, 131.798 cm³ deficit, remaining budget, 0 hulls.
- #2 at [39, 43]: 22 cells, 3.320 cm³ deficit, no 3x3, 0 hulls.
- #3 at [42, 40]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #4 at [44, 36]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #5 at [45, 11]: 582 cells, 143.575 cm³ deficit, accepted, 13 hulls.
- #6 at [49, 38]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #7 at [49, 51]: 350 cells, 38.136 cm³ deficit, accepted, 1 hulls.
- #8 at [49, 66]: 11 cells, 1.111 cm³ deficit, no 3x3, 0 hulls.
- #9 at [50, 34]: 6 cells, 0.622 cm³ deficit, no 3x3, 0 hulls.
- #10 at [82, 108]: 6 cells, 2.022 cm³ deficit, no 3x3, 0 hulls.
- #11 at [90, 108]: 5 cells, 2.727 cm³ deficit, no 3x3, 0 hulls.
- #12 at [93, 14]: 8 cells, 2.014 cm³ deficit, no 3x3, 0 hulls.
- #13 at [107, 108]: 1 cells, 0.670 cm³ deficit, no 3x3, 0 hulls.
- #14 at [110, 15]: 2 cells, 1.174 cm³ deficit, no 3x3, 0 hulls.
- #15 at [110, 30]: 202 cells, 34.594 cm³ deficit, accepted, 1 hulls.
- #16 at [111, 107]: 1 cells, 0.697 cm³ deficit, no 3x3, 0 hulls.
- #17 at [112, 16]: 2 cells, 0.732 cm³ deficit, no 3x3, 0 hulls.
- #18 at [112, 20]: 16 cells, 2.083 cm³ deficit, no 3x3, 0 hulls.
- #19 at [113, 106]: 1 cells, 0.307 cm³ deficit, no 3x3, 0 hulls.
- #20 at [114, 17]: 1 cells, 0.224 cm³ deficit, no 3x3, 0 hulls.
- #21 at [114, 105]: 1 cells, 0.179 cm³ deficit, no 3x3, 0 hulls.
- #22 at [115, 18]: 4 cells, 0.984 cm³ deficit, no 3x3, 0 hulls.
- #23 at [115, 103]: 2 cells, 0.424 cm³ deficit, no 3x3, 0 hulls.
- #24 at [116, 23]: 6 cells, 5.124 cm³ deficit, no 3x3, 0 hulls.
- #25 at [117, 35]: 12 cells, 9.695 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 142, 'max_short_mm': 12.2803, 'phantom_cells': 2618, 'max_phantom_mm': 25.6264}; after {'missing': 0, 'short_cells': 15, 'max_short_mm': 5.9599, 'phantom_cells': 2618, 'max_phantom_mm': 25.6264}.

- #1 at [44, 156]: 127 cells, 22.995 cm³ deficit, accepted, 1 hulls.
- #2 at [77, 178]: 13 cells, 1.628 cm³ deficit, no 3x3, 0 hulls.
- #3 at [78, 191]: 2 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
