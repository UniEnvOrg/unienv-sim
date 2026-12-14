# ABO B07P7NVGWX: cream oversized cushioned armchair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 10.0061573 of 10.0061573 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b071fmsmh4`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/21 patches, 16 hulls; skipped 5 without a hit and 24 with d>80 mm. Before {'missing': 5, 'short_cells': 10764, 'max_short_mm': 337.4027, 'phantom_cells': 448, 'max_phantom_mm': 25.1414}; after {'missing': 5, 'short_cells': 212, 'max_short_mm': 337.4027, 'phantom_cells': 492, 'max_phantom_mm': 25.1414}.

- #1 at [98, 51]: 1 cells, 0.149 cm³ deficit, no 3x3, 0 hulls.
- #2 at [98, 176]: 1 cells, 0.374 cm³ deficit, no 3x3, 0 hulls.
- #3 at [102, 51]: 1105 cells, 334.663 cm³ deficit, accepted, 2 hulls.
- #4 at [102, 170]: 143 cells, 33.397 cm³ deficit, no 3x3, 0 hulls.
- #5 at [103, 171]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #6 at [104, 79]: 2801 cells, 837.029 cm³ deficit, accepted, 3 hulls.
- #7 at [107, 77]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #8 at [135, 88]: 10 cells, 1.007 cm³ deficit, no 3x3, 0 hulls.
- #9 at [153, 127]: 42 cells, 4.766 cm³ deficit, accepted, 1 hulls.
- #10 at [167, 127]: 56 cells, 6.336 cm³ deficit, accepted, 1 hulls.
- #11 at [170, 166]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #12 at [177, 124]: 123 cells, 16.015 cm³ deficit, accepted, 1 hulls.
- #13 at [183, 11]: 1 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #14 at [183, 154]: 10 cells, 8.369 cm³ deficit, no 3x3, 0 hulls.
- #15 at [186, 10]: 7 cells, 3.173 cm³ deficit, no 3x3, 0 hulls.
- #16 at [187, 13]: 4 cells, 0.585 cm³ deficit, no 3x3, 0 hulls.
- #17 at [187, 211]: 3 cells, 0.381 cm³ deficit, no 3x3, 0 hulls.
- #18 at [187, 217]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #19 at [188, 17]: 2 cells, 0.238 cm³ deficit, no 3x3, 0 hulls.
- #20 at [188, 8]: 6425 cells, 1747.351 cm³ deficit, accepted, 8 hulls.
- #21 at [192, 9]: 1 cells, 1.001 cm³ deficit, no 3x3, 0 hulls.
back: 0/1 patches, 0 hulls; skipped 0 without a hit and 6 with d>80 mm. Before {'missing': 0, 'short_cells': 7178, 'max_short_mm': 186.1115, 'phantom_cells': 383, 'max_phantom_mm': 47.8142}; after {'missing': 0, 'short_cells': 7178, 'max_short_mm': 186.1115, 'phantom_cells': 383, 'max_phantom_mm': 47.8142}.

- #1 at [17, 122]: 7172 cells, 3508.518 cm³ deficit, remaining budget, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
