# ABO B07PC427H1: dark grey button tufted dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

22 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 22 → 22 (budget 64). Lost through-rays and signed premature hits: 6 → 6. Baseline covered scan area 1.5029008 of 1.5029027 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p6pbr3q`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 22 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/8 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4233, 'max_short_mm': 55.6512, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 24, 'max_short_mm': 49.5223, 'phantom_cells': 0, 'max_phantom_mm': 3.1814}.

- #1 at [41, 7]: 6 cells, 3.756 cm³ deficit, no 3x3, 0 hulls.
- #2 at [43, 31]: 924 cells, 121.736 cm³ deficit, accepted, 5 hulls.
- #3 at [48, 65]: 925 cells, 152.226 cm³ deficit, accepted, 1 hulls.
- #4 at [52, 4]: 2360 cells, 378.431 cm³ deficit, accepted, 1 hulls.
- #5 at [97, 3]: 3 cells, 0.313 cm³ deficit, no 3x3, 0 hulls.
- #6 at [122, 89]: 2 cells, 0.304 cm³ deficit, no 3x3, 0 hulls.
- #7 at [124, 90]: 8 cells, 3.792 cm³ deficit, no 3x3, 0 hulls.
- #8 at [128, 0]: 5 cells, 4.160 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 966, 'max_short_mm': 16.9799, 'phantom_cells': 876, 'max_phantom_mm': 13.4248}; after {'missing': 0, 'short_cells': 28, 'max_short_mm': 5.6208, 'phantom_cells': 878, 'max_phantom_mm': 13.4248}.

- #1 at [6, 114]: 102 cells, 11.303 cm³ deficit, accepted, 1 hulls.
- #2 at [6, 149]: 836 cells, 183.569 cm³ deficit, accepted, 1 hulls.
- #3 at [82, 195]: 2 cells, 0.252 cm³ deficit, no 3x3, 0 hulls.
- #4 at [83, 105]: 26 cells, 2.861 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 31 convex hulls including 9 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
