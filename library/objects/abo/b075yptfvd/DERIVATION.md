# ABO B075YPTFVD: amazon brand – rivet malida mid-century modern open back swivel kitchen counter height stool, charcoal

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

47 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 47 → 47 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 2.0282077 of 2.0282077 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075yq8qkt`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 47 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 7 hulls; skipped 7 without a hit and 0 with d>80 mm. Before {'missing': 7, 'short_cells': 2268, 'max_short_mm': 35.2164, 'phantom_cells': 2, 'max_phantom_mm': 4.803}; after {'missing': 7, 'short_cells': 16, 'max_short_mm': 9.7359, 'phantom_cells': 2, 'max_phantom_mm': 4.803}.

- #1 at [28, 37]: 772 cells, 108.747 cm³ deficit, accepted, 1 hulls.
- #2 at [37, 20]: 4 cells, 0.600 cm³ deficit, no 3x3, 0 hulls.
- #3 at [42, 19]: 7 cells, 0.907 cm³ deficit, no 3x3, 0 hulls.
- #4 at [45, 29]: 691 cells, 119.851 cm³ deficit, accepted, 2 hulls.
- #5 at [49, 18]: 4 cells, 0.553 cm³ deficit, no 3x3, 0 hulls.
- #6 at [64, 26]: 81 cells, 8.289 cm³ deficit, accepted, 1 hulls.
- #7 at [76, 21]: 636 cells, 77.969 cm³ deficit, accepted, 1 hulls.
- #8 at [89, 13]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #9 at [90, 10]: 72 cells, 17.149 cm³ deficit, accepted, 2 hulls.
back: 0/9 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 39, 'max_short_mm': 9.3696, 'phantom_cells': 322, 'max_phantom_mm': 10.4167}; after {'missing': 0, 'short_cells': 39, 'max_short_mm': 9.3696, 'phantom_cells': 322, 'max_phantom_mm': 10.4167}.

- #1 at [12, 175]: 2 cells, 0.288 cm³ deficit, no 3x3, 0 hulls.
- #2 at [25, 179]: 2 cells, 0.245 cm³ deficit, no 3x3, 0 hulls.
- #3 at [44, 178]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #4 at [82, 179]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #5 at [83, 151]: 22 cells, 3.145 cm³ deficit, no 3x3, 0 hulls.
- #6 at [92, 178]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #7 at [95, 169]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #8 at [95, 172]: 8 cells, 1.387 cm³ deficit, no 3x3, 0 hulls.
- #9 at [96, 168]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 54 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
