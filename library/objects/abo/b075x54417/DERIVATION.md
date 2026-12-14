# ABO B075X54417: amazon brand – stone & beam st. cloud modern armless straight back settee, moondust

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 29 → 29. Baseline covered scan area 8.0262421 of 8.0262421 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x4qfk2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/21 patches, 6 hulls; skipped 0 without a hit and 10 with d>80 mm. Before {'missing': 0, 'short_cells': 576, 'max_short_mm': 189.4805, 'phantom_cells': 1666, 'max_phantom_mm': 168.2681}; after {'missing': 0, 'short_cells': 196, 'max_short_mm': 189.4805, 'phantom_cells': 1666, 'max_phantom_mm': 168.2681}.

- #1 at [61, 23]: 37 cells, 4.594 cm³ deficit, no 3x3, 0 hulls.
- #2 at [61, 225]: 33 cells, 5.184 cm³ deficit, no 3x3, 0 hulls.
- #3 at [63, 27]: 1 cells, 0.170 cm³ deficit, no 3x3, 0 hulls.
- #4 at [64, 220]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #5 at [65, 32]: 1 cells, 0.153 cm³ deficit, no 3x3, 0 hulls.
- #6 at [66, 37]: 1 cells, 0.149 cm³ deficit, no 3x3, 0 hulls.
- #7 at [66, 215]: 1 cells, 0.153 cm³ deficit, no 3x3, 0 hulls.
- #8 at [85, 226]: 53 cells, 10.848 cm³ deficit, no 3x3, 0 hulls.
- #9 at [88, 21]: 121 cells, 26.751 cm³ deficit, accepted, 1 hulls.
- #10 at [140, 223]: 63 cells, 10.624 cm³ deficit, accepted, 1 hulls.
- #11 at [152, 26]: 6 cells, 0.629 cm³ deficit, no 3x3, 0 hulls.
- #12 at [157, 3]: 16 cells, 2.779 cm³ deficit, no 3x3, 0 hulls.
- #13 at [158, 229]: 6 cells, 0.891 cm³ deficit, no 3x3, 0 hulls.
- #14 at [159, 18]: 7 cells, 1.105 cm³ deficit, no 3x3, 0 hulls.
- #15 at [162, 26]: 15 cells, 1.569 cm³ deficit, no 3x3, 0 hulls.
- #16 at [163, 6]: 49 cells, 10.542 cm³ deficit, accepted, 1 hulls.
- #17 at [163, 244]: 3 cells, 0.336 cm³ deficit, no 3x3, 0 hulls.
- #18 at [165, 230]: 5 cells, 0.617 cm³ deficit, no 3x3, 0 hulls.
- #19 at [166, 233]: 21 cells, 4.049 cm³ deficit, accepted, 1 hulls.
- #20 at [167, 184]: 90 cells, 11.176 cm³ deficit, accepted, 1 hulls.
- #21 at [168, 35]: 36 cells, 3.906 cm³ deficit, accepted, 1 hulls.
back: 1/1 patches, 8 hulls; skipped 98 without a hit and 1 with d>80 mm. Before {'missing': 98, 'short_cells': 13647, 'max_short_mm': 80.5093, 'phantom_cells': 194, 'max_phantom_mm': 52.2877}; after {'missing': 98, 'short_cells': 1, 'max_short_mm': 80.5093, 'phantom_cells': 194, 'max_phantom_mm': 52.2877}.

- #1 at [21, 107]: 13646 cells, 7408.217 cm³ deficit, accepted, 8 hulls.


## Release checks

Final proxy: 62 convex hulls including 14 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
