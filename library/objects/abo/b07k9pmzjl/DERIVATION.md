# ABO B07K9PMZJL: amazon brand - movian dyvran 3-seater upholstered sofa, stain-resistant polyester, dust blue

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

47 bounded convex pieces. Connected components subdivided by 41 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 47 → 47 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 8.7864017 of 8.7870988 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075nnm243`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 47 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/5 patches, 14 hulls; skipped 113 without a hit and 204 with d>80 mm. Before {'missing': 113, 'short_cells': 2815, 'max_short_mm': 139.5206, 'phantom_cells': 616, 'max_phantom_mm': 66.9159}; after {'missing': 113, 'short_cells': 226, 'max_short_mm': 139.5206, 'phantom_cells': 616, 'max_phantom_mm': 66.9159}.

- #1 at [41, 195]: 4 cells, 0.410 cm³ deficit, no 3x3, 0 hulls.
- #2 at [46, 357]: 847 cells, 348.078 cm³ deficit, accepted, 7 hulls.
- #3 at [48, 191]: 138 cells, 14.600 cm³ deficit, accepted, 1 hulls.
- #4 at [49, 27]: 1438 cells, 472.730 cm³ deficit, accepted, 6 hulls.
- #5 at [165, 81]: 184 cells, 232.410 cm³ deficit, no 3x3, 0 hulls.
back: 0/1 patches, 0 hulls; skipped 12 without a hit and 0 with d>80 mm. Before {'missing': 12, 'short_cells': 4854, 'max_short_mm': 29.5163, 'phantom_cells': 10787, 'max_phantom_mm': 45.2593}; after {'missing': 12, 'short_cells': 4854, 'max_short_mm': 29.5163, 'phantom_cells': 10787, 'max_phantom_mm': 45.2593}.

- #1 at [20, 135]: 4854 cells, 1056.892 cm³ deficit, remaining budget, 0 hulls.


## Release checks

Final proxy: 61 convex hulls including 14 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
