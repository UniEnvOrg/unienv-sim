# ABO B07DB92L1K: amazon brand – ravenna home raymond casual nailhead trim sofa, light grey

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

20 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 20 → 20 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 13.6531050 of 13.6966055 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07db8xgy2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 20 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/14 patches, 6 hulls; skipped 0 without a hit and 92 with d>80 mm. Before {'missing': 0, 'short_cells': 23089, 'max_short_mm': 144.4839, 'phantom_cells': 94, 'max_phantom_mm': 7.1266}; after {'missing': 0, 'short_cells': 16504, 'max_short_mm': 144.4839, 'phantom_cells': 94, 'max_phantom_mm': 7.1266}.

- #1 at [54, 133]: 2 cells, 1.620 cm³ deficit, no 3x3, 0 hulls.
- #2 at [54, 249]: 2 cells, 2.656 cm³ deficit, no 3x3, 0 hulls.
- #3 at [57, 23]: 16371 cells, 3343.249 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [60, 270]: 4839 cells, 867.495 cm³ deficit, accepted, 2 hulls.
- #5 at [62, 255]: 2 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #6 at [63, 254]: 619 cells, 91.545 cm³ deficit, accepted, 1 hulls.
- #7 at [65, 228]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #8 at [67, 307]: 418 cells, 55.950 cm³ deficit, accepted, 1 hulls.
- #9 at [139, 243]: 34 cells, 4.070 cm³ deficit, accepted, 1 hulls.
- #10 at [144, 22]: 19 cells, 11.235 cm³ deficit, no 3x3, 0 hulls.
- #11 at [152, 271]: 675 cells, 136.521 cm³ deficit, accepted, 1 hulls.
- #12 at [155, 253]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #13 at [156, 362]: 4 cells, 1.381 cm³ deficit, no 3x3, 0 hulls.
- #14 at [161, 260]: 9 cells, 0.971 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1864, 'max_short_mm': 26.649, 'phantom_cells': 18, 'max_phantom_mm': 11.3422}; after {'missing': 0, 'short_cells': 2, 'max_short_mm': 4.3099, 'phantom_cells': 18, 'max_phantom_mm': 11.3422}.

- #1 at [251, 131]: 1845 cells, 534.062 cm³ deficit, accepted, 2 hulls.
- #2 at [356, 141]: 2 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #3 at [358, 180]: 17 cells, 1.999 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 29 convex hulls including 9 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
