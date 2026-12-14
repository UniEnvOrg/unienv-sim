# ABO B07TYTR8M3: amazon brand – rivet whit contemporary leather bar stool with gold accents, light brown

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 26 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 44 → 44 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.3686225 of 1.3686225 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07tytnn3w`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 44 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/13 patches, 11 hulls; skipped 0 without a hit and 10 with d>80 mm. Before {'missing': 0, 'short_cells': 1558, 'max_short_mm': 451.5622, 'phantom_cells': 1, 'max_phantom_mm': 4.3043}; after {'missing': 0, 'short_cells': 39, 'max_short_mm': 451.5622, 'phantom_cells': 1, 'max_phantom_mm': 4.3043}.

- #1 at [25, 48]: 126 cells, 13.812 cm³ deficit, accepted, 1 hulls.
- #2 at [29, 15]: 2 cells, 0.348 cm³ deficit, no 3x3, 0 hulls.
- #3 at [31, 8]: 100 cells, 26.122 cm³ deficit, accepted, 1 hulls.
- #4 at [31, 82]: 417 cells, 73.730 cm³ deficit, accepted, 5 hulls.
- #5 at [41, 24]: 666 cells, 78.609 cm³ deficit, accepted, 1 hulls.
- #6 at [48, 2]: 5 cells, 1.408 cm³ deficit, no 3x3, 0 hulls.
- #7 at [48, 95]: 7 cells, 1.925 cm³ deficit, no 3x3, 0 hulls.
- #8 at [53, 3]: 20 cells, 12.020 cm³ deficit, accepted, 2 hulls.
- #9 at [76, 6]: 8 cells, 1.710 cm³ deficit, no 3x3, 0 hulls.
- #10 at [89, 7]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #11 at [93, 26]: 190 cells, 75.324 cm³ deficit, accepted, 1 hulls.
- #12 at [95, 12]: 2 cells, 0.878 cm³ deficit, no 3x3, 0 hulls.
- #13 at [96, 18]: 4 cells, 3.486 cm³ deficit, no 3x3, 0 hulls.
back: 5/9 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 335, 'max_short_mm': 11.8656, 'phantom_cells': 29, 'max_phantom_mm': 7.2344}; after {'missing': 0, 'short_cells': 7, 'max_short_mm': 5.7459, 'phantom_cells': 29, 'max_phantom_mm': 7.2344}.

- #1 at [7, 189]: 38 cells, 6.958 cm³ deficit, accepted, 1 hulls.
- #2 at [13, 199]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
- #3 at [15, 190]: 22 cells, 3.557 cm³ deficit, accepted, 1 hulls.
- #4 at [20, 193]: 115 cells, 17.946 cm³ deficit, accepted, 1 hulls.
- #5 at [56, 197]: 88 cells, 15.051 cm³ deficit, accepted, 1 hulls.
- #6 at [80, 186]: 65 cells, 9.266 cm³ deficit, accepted, 1 hulls.
- #7 at [80, 201]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #8 at [89, 194]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #9 at [90, 189]: 4 cells, 0.481 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 60 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
