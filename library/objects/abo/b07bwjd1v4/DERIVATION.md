# ABO B07BWJD1V4: amazon brand – rivet sloane mid-century modern loveseat with tufted back, denim

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

33 bounded convex pieces. Connected components subdivided by 21 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 33 → 33 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.2066415 of 10.2112456 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b072pzvy6c`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 33 unchanged existing pieces + 17 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/10 patches, 6 hulls; skipped 1 without a hit and 173 with d>80 mm. Before {'missing': 1, 'short_cells': 19541, 'max_short_mm': 187.4171, 'phantom_cells': 24, 'max_phantom_mm': 5.7384}; after {'missing': 1, 'short_cells': 280, 'max_short_mm': 187.4171, 'phantom_cells': 24, 'max_phantom_mm': 5.7384}.

- #1 at [61, 129]: 10247 cells, 1886.036 cm³ deficit, accepted, 2 hulls.
- #2 at [62, 29]: 2 cells, 0.232 cm³ deficit, no 3x3, 0 hulls.
- #3 at [62, 299]: 2 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #4 at [62, 269]: 2362 cells, 401.348 cm³ deficit, accepted, 1 hulls.
- #5 at [63, 26]: 5495 cells, 945.268 cm³ deficit, accepted, 1 hulls.
- #6 at [72, 234]: 690 cells, 89.389 cm³ deficit, accepted, 1 hulls.
- #7 at [78, 98]: 446 cells, 54.567 cm³ deficit, accepted, 1 hulls.
- #8 at [149, 303]: 33 cells, 4.204 cm³ deficit, no 3x3, 0 hulls.
- #9 at [185, 98]: 85 cells, 54.240 cm³ deficit, no 3x3, 0 hulls.
- #10 at [186, 297]: 6 cells, 3.845 cm³ deficit, no 3x3, 0 hulls.
back: 9/11 patches, 11 hulls; skipped 6 without a hit and 74 with d>80 mm. Before {'missing': 6, 'short_cells': 5895, 'max_short_mm': 178.3466, 'phantom_cells': 5171, 'max_phantom_mm': 27.0242}; after {'missing': 6, 'short_cells': 98, 'max_short_mm': 178.3466, 'phantom_cells': 5225, 'max_phantom_mm': 27.0242}.

- #1 at [26, 108]: 1645 cells, 388.973 cm³ deficit, accepted, 2 hulls.
- #2 at [68, 108]: 484 cells, 71.166 cm³ deficit, accepted, 1 hulls.
- #3 at [115, 158]: 561 cells, 85.749 cm³ deficit, accepted, 1 hulls.
- #4 at [116, 108]: 426 cells, 56.376 cm³ deficit, accepted, 1 hulls.
- #5 at [167, 108]: 292 cells, 34.203 cm³ deficit, accepted, 1 hulls.
- #6 at [168, 153]: 582 cells, 78.360 cm³ deficit, accepted, 1 hulls.
- #7 at [175, 177]: 21 cells, 3.087 cm³ deficit, no 3x3, 0 hulls.
- #8 at [215, 108]: 101 cells, 10.470 cm³ deficit, accepted, 1 hulls.
- #9 at [215, 150]: 756 cells, 104.102 cm³ deficit, accepted, 1 hulls.
- #10 at [235, 178]: 3 cells, 1.619 cm³ deficit, no 3x3, 0 hulls.
- #11 at [258, 108]: 950 cells, 246.535 cm³ deficit, accepted, 2 hulls.


## Release checks

Final proxy: 50 convex hulls including 17 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
