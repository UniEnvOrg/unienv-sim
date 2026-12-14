# ABO B07B4M364Y: amazon brand – stone & beam appleton farmhouse recliner, khaki

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 16 → 16. Baseline covered scan area 9.2099163 of 9.2202563 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07b4m5cw8`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/23 patches, 3 hulls; skipped 0 without a hit and 9 with d>80 mm. Before {'missing': 0, 'short_cells': 6665, 'max_short_mm': 154.1775, 'phantom_cells': 374, 'max_phantom_mm': 291.3284}; after {'missing': 0, 'short_cells': 149, 'max_short_mm': 154.1775, 'phantom_cells': 374, 'max_phantom_mm': 291.3284}.

- #1 at [84, 152]: 3 cells, 0.322 cm³ deficit, no 3x3, 0 hulls.
- #2 at [85, 143]: 2 cells, 1.610 cm³ deficit, no 3x3, 0 hulls.
- #3 at [86, 42]: 1 cells, 0.687 cm³ deficit, no 3x3, 0 hulls.
- #4 at [86, 46]: 1 cells, 0.178 cm³ deficit, no 3x3, 0 hulls.
- #5 at [86, 137]: 2 cells, 0.225 cm³ deficit, no 3x3, 0 hulls.
- #6 at [86, 145]: 1 cells, 1.313 cm³ deficit, no 3x3, 0 hulls.
- #7 at [87, 41]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #8 at [87, 55]: 2 cells, 0.348 cm³ deficit, no 3x3, 0 hulls.
- #9 at [87, 130]: 6 cells, 0.743 cm³ deficit, no 3x3, 0 hulls.
- #10 at [88, 58]: 3 cells, 0.352 cm³ deficit, no 3x3, 0 hulls.
- #11 at [88, 49]: 6518 cells, 1131.580 cm³ deficit, accepted, 3 hulls.
- #12 at [89, 61]: 29 cells, 4.583 cm³ deficit, no 3x3, 0 hulls.
- #13 at [91, 40]: 38 cells, 6.741 cm³ deficit, no 3x3, 0 hulls.
- #14 at [117, 146]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #15 at [139, 40]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #16 at [161, 36]: 6 cells, 0.756 cm³ deficit, no 3x3, 0 hulls.
- #17 at [170, 37]: 13 cells, 1.748 cm³ deficit, no 3x3, 0 hulls.
- #18 at [186, 41]: 7 cells, 0.920 cm³ deficit, no 3x3, 0 hulls.
- #19 at [191, 150]: 2 cells, 0.845 cm³ deficit, no 3x3, 0 hulls.
- #20 at [192, 35]: 7 cells, 4.722 cm³ deficit, no 3x3, 0 hulls.
- #21 at [193, 151]: 5 cells, 3.313 cm³ deficit, no 3x3, 0 hulls.
- #22 at [196, 41]: 6 cells, 0.944 cm³ deficit, no 3x3, 0 hulls.
- #23 at [197, 147]: 1 cells, 0.227 cm³ deficit, no 3x3, 0 hulls.
back: 1/5 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 182, 'max_short_mm': 7.3761, 'phantom_cells': 7106, 'max_phantom_mm': 46.6664}; after {'missing': 0, 'short_cells': 31, 'max_short_mm': 7.3761, 'phantom_cells': 7106, 'max_phantom_mm': 46.6664}.

- #1 at [48, 147]: 151 cells, 21.302 cm³ deficit, accepted, 1 hulls.
- #2 at [74, 215]: 5 cells, 0.542 cm³ deficit, no 3x3, 0 hulls.
- #3 at [83, 144]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #4 at [143, 200]: 14 cells, 1.683 cm³ deficit, no 3x3, 0 hulls.
- #5 at [143, 221]: 11 cells, 1.522 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 52 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
