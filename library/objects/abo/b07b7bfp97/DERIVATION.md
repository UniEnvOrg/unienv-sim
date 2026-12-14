# ABO B07B7BFP97: dark grey upholstered chair with a tall back and dark wooden legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 42 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 10 → 10. Baseline covered scan area 1.8308079 of 1.8308079 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07b78m186`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/10 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1852, 'max_short_mm': 58.3622, 'phantom_cells': 879, 'max_phantom_mm': 61.5726}; after {'missing': 0, 'short_cells': 22, 'max_short_mm': 19.2404, 'phantom_cells': 879, 'max_phantom_mm': 61.5726}.

- #1 at [40, 55]: 361 cells, 85.345 cm³ deficit, accepted, 3 hulls.
- #2 at [42, 28]: 10 cells, 2.147 cm³ deficit, no 3x3, 0 hulls.
- #3 at [44, 27]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #4 at [50, 21]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #5 at [51, 6]: 263 cells, 135.729 cm³ deficit, accepted, 1 hulls.
- #6 at [58, 42]: 617 cells, 75.839 cm³ deficit, accepted, 1 hulls.
- #7 at [107, 26]: 141 cells, 15.404 cm³ deficit, accepted, 1 hulls.
- #8 at [124, 7]: 448 cells, 139.948 cm³ deficit, accepted, 1 hulls.
- #9 at [125, 6]: 7 cells, 0.844 cm³ deficit, no 3x3, 0 hulls.
- #10 at [126, 95]: 3 cells, 0.875 cm³ deficit, no 3x3, 0 hulls.
back: 0/4 patches, 0 hulls; skipped 6 without a hit and 0 with d>80 mm. Before {'missing': 6, 'short_cells': 72, 'max_short_mm': 26.1929, 'phantom_cells': 1750, 'max_phantom_mm': 16.2951}; after {'missing': 6, 'short_cells': 72, 'max_short_mm': 26.1929, 'phantom_cells': 1750, 'max_phantom_mm': 16.2951}.

- #1 at [6, 176]: 47 cells, 8.846 cm³ deficit, no 3x3, 0 hulls.
- #2 at [38, 178]: 19 cells, 2.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [86, 189]: 4 cells, 0.509 cm³ deficit, no 3x3, 0 hulls.
- #4 at [90, 188]: 2 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 55 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
