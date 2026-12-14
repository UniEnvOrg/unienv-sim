# ABO B07J2YB48B: amazon brand – rivet abel modern contemporary sofa, charcoal

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 26 → 26. Baseline covered scan area 11.8758764 of 11.8898895 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07j2jgxd7`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/7 patches, 5 hulls; skipped 0 without a hit and 121 with d>80 mm. Before {'missing': 0, 'short_cells': 2721, 'max_short_mm': 147.1405, 'phantom_cells': 2168, 'max_phantom_mm': 96.2158}; after {'missing': 0, 'short_cells': 1528, 'max_short_mm': 147.1405, 'phantom_cells': 2168, 'max_phantom_mm': 96.2158}.

- #1 at [53, 380]: 733 cells, 255.215 cm³ deficit, remaining budget, 0 hulls.
- #2 at [54, 20]: 1193 cells, 450.995 cm³ deficit, accepted, 5 hulls.
- #3 at [76, 15]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #4 at [145, 375]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [148, 96]: 14 cells, 1.420 cm³ deficit, no 3x3, 0 hulls.
- #6 at [158, 286]: 614 cells, 86.573 cm³ deficit, remaining budget, 0 hulls.
- #7 at [161, 103]: 43 cells, 4.357 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 11 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 4042, 'max_short_mm': 54.2979, 'phantom_cells': 1913, 'max_phantom_mm': 36.4218}; after {'missing': 2, 'short_cells': 0, 'max_short_mm': 3.9982, 'phantom_cells': 2294, 'max_phantom_mm': 36.4218}.

- #1 at [20, 118]: 4042 cells, 1012.320 cm³ deficit, accepted, 11 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
