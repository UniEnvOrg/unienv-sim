# ABO B07P8STB67: charcoal leather armchair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 10 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 26 → 26 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 8.4179264 of 8.4179269 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p9y5sdp`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 26 unchanged existing pieces + 29 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/7 patches, 27 hulls; skipped 0 without a hit and 65 with d>80 mm. Before {'missing': 0, 'short_cells': 14522, 'max_short_mm': 289.7441, 'phantom_cells': 2, 'max_phantom_mm': 4.1377}; after {'missing': 0, 'short_cells': 67, 'max_short_mm': 289.7441, 'phantom_cells': 2, 'max_phantom_mm': 4.1377}.

- #1 at [47, 4]: 913 cells, 162.346 cm³ deficit, accepted, 1 hulls.
- #2 at [47, 177]: 847 cells, 133.307 cm³ deficit, accepted, 1 hulls.
- #3 at [47, 191]: 145 cells, 15.665 cm³ deficit, accepted, 1 hulls.
- #4 at [70, 26]: 12422 cells, 3598.207 cm³ deficit, accepted, 23 hulls.
- #5 at [71, 27]: 2 cells, 0.358 cm³ deficit, no 3x3, 0 hulls.
- #6 at [138, 20]: 127 cells, 16.372 cm³ deficit, accepted, 1 hulls.
- #7 at [181, 189]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1387, 'max_short_mm': 33.6908, 'phantom_cells': 0, 'max_phantom_mm': 1.4326}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.5786, 'phantom_cells': 0, 'max_phantom_mm': 2.6331}.

- #1 at [29, 142]: 1386 cells, 654.486 cm³ deficit, accepted, 2 hulls.
- #2 at [97, 177]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 55 convex hulls including 29 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
