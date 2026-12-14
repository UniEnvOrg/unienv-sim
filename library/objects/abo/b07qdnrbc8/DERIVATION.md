# ABO B07QDNRBC8: black dining chair with nailhead trim

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 12 → 12 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 1.4374634 of 1.4471950 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qk2jk3y`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 12 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/8 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4044, 'max_short_mm': 43.8133, 'phantom_cells': 0, 'max_phantom_mm': 0.2978}; after {'missing': 0, 'short_cells': 3, 'max_short_mm': 4.6059, 'phantom_cells': 0, 'max_phantom_mm': 0.6042}.

- #1 at [33, 3]: 1251 cells, 285.185 cm³ deficit, accepted, 1 hulls.
- #2 at [33, 75]: 977 cells, 222.806 cm³ deficit, accepted, 1 hulls.
- #3 at [36, 28]: 1331 cells, 222.083 cm³ deficit, accepted, 1 hulls.
- #4 at [108, 15]: 87 cells, 9.427 cm³ deficit, accepted, 1 hulls.
- #5 at [116, 2]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #6 at [117, 17]: 395 cells, 82.731 cm³ deficit, accepted, 1 hulls.
- #7 at [124, 3]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #8 at [124, 8]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4623, 'max_short_mm': 23.1307, 'phantom_cells': 0, 'max_phantom_mm': 0.8943}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9713, 'phantom_cells': 0, 'max_phantom_mm': 3.6047}.

- #1 at [8, 118]: 4623 cells, 1083.987 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 18 convex hulls including 6 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
