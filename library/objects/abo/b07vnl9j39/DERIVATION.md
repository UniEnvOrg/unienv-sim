# ABO B07VNL9J39: amazon brand - movian morat - divano a 2 posti, marrone

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 12 → 12 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.7218344 of 10.7218344 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vst144l`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 12 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 9/12 patches, 11 hulls; skipped 65 without a hit and 124 with d>80 mm. Before {'missing': 65, 'short_cells': 16218, 'max_short_mm': 319.2902, 'phantom_cells': 0, 'max_phantom_mm': 0.1751}; after {'missing': 65, 'short_cells': 122, 'max_short_mm': 319.2902, 'phantom_cells': 0, 'max_phantom_mm': 3.2021}.

- #1 at [59, 139]: 1182 cells, 405.585 cm³ deficit, accepted, 3 hulls.
- #2 at [60, 34]: 784 cells, 174.660 cm³ deficit, accepted, 1 hulls.
- #3 at [60, 255]: 915 cells, 153.254 cm³ deficit, accepted, 1 hulls.
- #4 at [61, 158]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #5 at [62, 40]: 5557 cells, 670.320 cm³ deficit, accepted, 1 hulls.
- #6 at [62, 142]: 4 cells, 0.424 cm³ deficit, no 3x3, 0 hulls.
- #7 at [62, 159]: 6895 cells, 1029.586 cm³ deficit, accepted, 1 hulls.
- #8 at [98, 155]: 66 cells, 6.952 cm³ deficit, accepted, 1 hulls.
- #9 at [161, 50]: 76 cells, 8.300 cm³ deficit, accepted, 1 hulls.
- #10 at [173, 47]: 337 cells, 205.751 cm³ deficit, accepted, 1 hulls.
- #11 at [173, 166]: 269 cells, 112.322 cm³ deficit, accepted, 1 hulls.
- #12 at [174, 39]: 8 cells, 1.060 cm³ deficit, no 3x3, 0 hulls.
back: 5/10 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1788, 'max_short_mm': 46.5992, 'phantom_cells': 0, 'max_phantom_mm': 2.0886}; after {'missing': 0, 'short_cells': 29, 'max_short_mm': 29.2149, 'phantom_cells': 0, 'max_phantom_mm': 2.0886}.

- #1 at [152, 99]: 3 cells, 1.421 cm³ deficit, no 3x3, 0 hulls.
- #2 at [153, 103]: 7 cells, 3.216 cm³ deficit, no 3x3, 0 hulls.
- #3 at [154, 111]: 9 cells, 1.672 cm³ deficit, no 3x3, 0 hulls.
- #4 at [154, 132]: 288 cells, 68.870 cm³ deficit, accepted, 1 hulls.
- #5 at [158, 127]: 95 cells, 10.426 cm³ deficit, accepted, 1 hulls.
- #6 at [165, 131]: 1026 cells, 114.951 cm³ deficit, accepted, 1 hulls.
- #7 at [235, 112]: 255 cells, 29.221 cm³ deficit, accepted, 1 hulls.
- #8 at [247, 157]: 9 cells, 1.952 cm³ deficit, no 3x3, 0 hulls.
- #9 at [262, 156]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #10 at [264, 132]: 95 cells, 14.312 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 28 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
