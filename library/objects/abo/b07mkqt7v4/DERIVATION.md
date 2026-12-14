# ABO B07MKQT7V4: amazonbasics classic, adjustable, swivel office desk chair with casters and twill fabric, brick red

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 37 → 37. Baseline covered scan area 1.7050049 of 1.7054572 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07mdjykxr`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/19 patches, 13 hulls; skipped 13 without a hit and 0 with d>80 mm. Before {'missing': 13, 'short_cells': 1110, 'max_short_mm': 58.1, 'phantom_cells': 47, 'max_phantom_mm': 148.9333}; after {'missing': 13, 'short_cells': 270, 'max_short_mm': 31.1363, 'phantom_cells': 47, 'max_phantom_mm': 148.9333}.

- #1 at [32, 32]: 382 cells, 137.670 cm³ deficit, accepted, 9 hulls.
- #2 at [37, 86]: 2 cells, 0.546 cm³ deficit, no 3x3, 0 hulls.
- #3 at [38, 89]: 1 cells, 0.168 cm³ deficit, no 3x3, 0 hulls.
- #4 at [43, 31]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #5 at [43, 76]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #6 at [45, 101]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #7 at [46, 28]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.
- #8 at [46, 103]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
- #9 at [47, 21]: 112 cells, 27.565 cm³ deficit, no feasible cut, 0 hulls.
- #10 at [47, 104]: 122 cells, 25.100 cm³ deficit, remaining budget, 0 hulls.
- #11 at [61, 35]: 92 cells, 9.606 cm³ deficit, accepted, 1 hulls.
- #12 at [64, 91]: 71 cells, 7.423 cm³ deficit, accepted, 1 hulls.
- #13 at [92, 20]: 12 cells, 2.751 cm³ deficit, no 3x3, 0 hulls.
- #14 at [100, 40]: 182 cells, 19.711 cm³ deficit, accepted, 1 hulls.
- #15 at [107, 24]: 2 cells, 0.207 cm³ deficit, no 3x3, 0 hulls.
- #16 at [107, 57]: 113 cells, 41.282 cm³ deficit, accepted, 1 hulls.
- #17 at [108, 26]: 3 cells, 0.392 cm³ deficit, no 3x3, 0 hulls.
- #18 at [109, 31]: 2 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #19 at [111, 48]: 8 cells, 1.219 cm³ deficit, no 3x3, 0 hulls.
back: 2/11 patches, 2 hulls; skipped 7 without a hit and 0 with d>80 mm. Before {'missing': 7, 'short_cells': 793, 'max_short_mm': 20.0587, 'phantom_cells': 428, 'max_phantom_mm': 13.827}; after {'missing': 7, 'short_cells': 70, 'max_short_mm': 19.4893, 'phantom_cells': 428, 'max_phantom_mm': 13.827}.

- #1 at [30, 154]: 4 cells, 0.448 cm³ deficit, no 3x3, 0 hulls.
- #2 at [32, 157]: 1 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #3 at [33, 158]: 2 cells, 0.484 cm³ deficit, no 3x3, 0 hulls.
- #4 at [35, 159]: 29 cells, 7.474 cm³ deficit, no 3x3, 0 hulls.
- #5 at [43, 102]: 427 cells, 102.615 cm³ deficit, accepted, 1 hulls.
- #6 at [74, 102]: 296 cells, 70.541 cm³ deficit, accepted, 1 hulls.
- #7 at [76, 161]: 4 cells, 0.459 cm³ deficit, no 3x3, 0 hulls.
- #8 at [87, 161]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #9 at [92, 160]: 2 cells, 0.553 cm³ deficit, no 3x3, 0 hulls.
- #10 at [97, 147]: 26 cells, 4.653 cm³ deficit, no 3x3, 0 hulls.
- #11 at [102, 146]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 63 convex hulls including 15 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
