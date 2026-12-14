# ABO B07QHYDDLP: amazon brand – rivet damien mid-century modern channel-backed loveseat sofa, felt grey

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.9364368 of 10.9364368 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qjwxmst`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 14 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/9 patches, 2 hulls; skipped 0 without a hit and 8 with d>80 mm. Before {'missing': 0, 'short_cells': 24172, 'max_short_mm': 156.2526, 'phantom_cells': 149, 'max_phantom_mm': 81.3699}; after {'missing': 0, 'short_cells': 19633, 'max_short_mm': 156.2526, 'phantom_cells': 149, 'max_phantom_mm': 81.3699}.

- #1 at [59, 27]: 19556 cells, 4244.382 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [61, 41]: 4 cells, 0.619 cm³ deficit, no 3x3, 0 hulls.
- #3 at [62, 32]: 7 cells, 0.909 cm³ deficit, no 3x3, 0 hulls.
- #4 at [148, 205]: 78 cells, 8.037 cm³ deficit, accepted, 1 hulls.
- #5 at [156, 33]: 4461 cells, 720.536 cm³ deficit, accepted, 1 hulls.
- #6 at [170, 28]: 21 cells, 2.282 cm³ deficit, no 3x3, 0 hulls.
- #7 at [170, 287]: 2 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #8 at [173, 25]: 24 cells, 14.662 cm³ deficit, no 3x3, 0 hulls.
- #9 at [174, 288]: 11 cells, 7.235 cm³ deficit, no 3x3, 0 hulls.
back: 6/6 patches, 13 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 7100, 'max_short_mm': 73.8847, 'phantom_cells': 801, 'max_phantom_mm': 12.7025}; after {'missing': 1, 'short_cells': 0, 'max_short_mm': 3.9989, 'phantom_cells': 801, 'max_phantom_mm': 12.7025}.

- #1 at [25, 113]: 4611 cells, 1818.288 cm³ deficit, accepted, 8 hulls.
- #2 at [203, 115]: 592 cells, 105.885 cm³ deficit, accepted, 1 hulls.
- #3 at [225, 115]: 612 cells, 109.560 cm³ deficit, accepted, 1 hulls.
- #4 at [247, 153]: 62 cells, 10.193 cm³ deficit, accepted, 1 hulls.
- #5 at [248, 114]: 520 cells, 106.090 cm³ deficit, accepted, 1 hulls.
- #6 at [270, 113]: 703 cells, 230.256 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 29 convex hulls including 15 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy ottoman label corrected: the scan and listing show a sofa. No change to scan size.
