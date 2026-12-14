# ABO B082QB3DJL: amazon brand – stone & beam myrtle upholstered accent chair, sandstone

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 12 → 12. Baseline covered scan area 4.1845653 of 4.1846247 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b082q955ws`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 2 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/16 patches, 0 hulls; skipped 0 without a hit and 11 with d>80 mm. Before {'missing': 0, 'short_cells': 6491, 'max_short_mm': 98.5086, 'phantom_cells': 11, 'max_phantom_mm': 280.385}; after {'missing': 0, 'short_cells': 6491, 'max_short_mm': 98.5086, 'phantom_cells': 11, 'max_phantom_mm': 280.385}.

- #1 at [52, 31]: 4 cells, 6.238 cm³ deficit, no 3x3, 0 hulls.
- #2 at [53, 119]: 3 cells, 3.343 cm³ deficit, no 3x3, 0 hulls.
- #3 at [54, 35]: 2 cells, 0.321 cm³ deficit, no 3x3, 0 hulls.
- #4 at [54, 116]: 1 cells, 0.198 cm³ deficit, no 3x3, 0 hulls.
- #5 at [55, 38]: 14 cells, 2.092 cm³ deficit, no 3x3, 0 hulls.
- #6 at [55, 97]: 25 cells, 3.905 cm³ deficit, no 3x3, 0 hulls.
- #7 at [57, 49]: 6 cells, 1.033 cm³ deficit, no 3x3, 0 hulls.
- #8 at [58, 58]: 5 cells, 0.994 cm³ deficit, no 3x3, 0 hulls.
- #9 at [58, 89]: 8 cells, 1.445 cm³ deficit, no 3x3, 0 hulls.
- #10 at [63, 26]: 6405 cells, 1106.807 cm³ deficit, no feasible cut, 0 hulls.
- #11 at [149, 28]: 1 cells, 1.311 cm³ deficit, no 3x3, 0 hulls.
- #12 at [150, 123]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #13 at [151, 122]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #14 at [152, 18]: 1 cells, 0.172 cm³ deficit, no 3x3, 0 hulls.
- #15 at [152, 120]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #16 at [152, 133]: 2 cells, 0.549 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2377, 'max_short_mm': 15.6189, 'phantom_cells': 196, 'max_phantom_mm': 86.0642}; after {'missing': 0, 'short_cells': 7, 'max_short_mm': 10.2105, 'phantom_cells': 196, 'max_phantom_mm': 86.0642}.

- #1 at [24, 126]: 96 cells, 15.300 cm³ deficit, accepted, 1 hulls.
- #2 at [24, 129]: 2275 cells, 542.305 cm³ deficit, accepted, 1 hulls.
- #3 at [31, 152]: 1 cells, 0.303 cm³ deficit, no 3x3, 0 hulls.
- #4 at [107, 122]: 4 cells, 0.424 cm³ deficit, no 3x3, 0 hulls.
- #5 at [121, 151]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 50 convex hulls including 2 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
