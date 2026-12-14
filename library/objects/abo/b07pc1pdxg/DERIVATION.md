# ABO B07PC1PDXG: amazon brand – rivet cove mid-century modern tufted sofa with tapered legs, caramel

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 19 → 19 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 11.9331940 of 11.9331940 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b072pzvy6h`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 19 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/8 patches, 7 hulls; skipped 5 without a hit and 31 with d>80 mm. Before {'missing': 5, 'short_cells': 4155, 'max_short_mm': 150.6343, 'phantom_cells': 7551, 'max_phantom_mm': 20.1704}; after {'missing': 5, 'short_cells': 3784, 'max_short_mm': 150.6343, 'phantom_cells': 7551, 'max_phantom_mm': 20.1704}.

- #1 at [65, 26]: 3753 cells, 1468.082 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [89, 192]: 76 cells, 8.287 cm³ deficit, accepted, 1 hulls.
- #3 at [90, 163]: 70 cells, 7.576 cm³ deficit, accepted, 1 hulls.
- #4 at [127, 322]: 79 cells, 8.511 cm³ deficit, accepted, 1 hulls.
- #5 at [157, 67]: 74 cells, 8.359 cm³ deficit, accepted, 1 hulls.
- #6 at [158, 60]: 22 cells, 2.353 cm³ deficit, accepted, 1 hulls.
- #7 at [158, 92]: 32 cells, 3.363 cm³ deficit, accepted, 1 hulls.
- #8 at [158, 109]: 18 cells, 1.851 cm³ deficit, accepted, 1 hulls.
back: 2/7 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3906, 'max_short_mm': 24.0116, 'phantom_cells': 298, 'max_phantom_mm': 22.0363}; after {'missing': 0, 'short_cells': 22, 'max_short_mm': 14.4347, 'phantom_cells': 301, 'max_phantom_mm': 22.0363}.

- #1 at [28, 102]: 3747 cells, 1069.121 cm³ deficit, accepted, 7 hulls.
- #2 at [28, 174]: 2 cells, 0.598 cm³ deficit, no 3x3, 0 hulls.
- #3 at [136, 146]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #4 at [137, 145]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.
- #5 at [144, 136]: 137 cells, 22.917 cm³ deficit, accepted, 1 hulls.
- #6 at [147, 176]: 11 cells, 1.481 cm³ deficit, no 3x3, 0 hulls.
- #7 at [178, 167]: 7 cells, 1.687 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 34 convex hulls including 15 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
