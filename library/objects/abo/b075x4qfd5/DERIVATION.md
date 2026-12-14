# ABO B075X4QFD5: brown leather armchair with rolled arms

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 30 → 30 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 8.1655083 of 8.1655083 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x33sr9`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 30 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/18 patches, 8 hulls; skipped 0 without a hit and 2 with d>80 mm. Before {'missing': 0, 'short_cells': 12054, 'max_short_mm': 146.46, 'phantom_cells': 0, 'max_phantom_mm': 1.6111}; after {'missing': 0, 'short_cells': 279, 'max_short_mm': 146.46, 'phantom_cells': 0, 'max_phantom_mm': 3.9436}.

- #1 at [50, 3]: 11 cells, 1.629 cm³ deficit, no 3x3, 0 hulls.
- #2 at [56, 193]: 12 cells, 2.076 cm³ deficit, no 3x3, 0 hulls.
- #3 at [64, 2]: 13 cells, 3.658 cm³ deficit, no 3x3, 0 hulls.
- #4 at [69, 29]: 8 cells, 1.170 cm³ deficit, no 3x3, 0 hulls.
- #5 at [70, 33]: 1 cells, 0.492 cm³ deficit, no 3x3, 0 hulls.
- #6 at [72, 36]: 11775 cells, 3316.246 cm³ deficit, accepted, 8 hulls.
- #7 at [72, 193]: 31 cells, 5.611 cm³ deficit, no 3x3, 0 hulls.
- #8 at [80, 3]: 44 cells, 6.656 cm³ deficit, no 3x3, 0 hulls.
- #9 at [88, 29]: 13 cells, 1.584 cm³ deficit, no 3x3, 0 hulls.
- #10 at [109, 192]: 35 cells, 4.166 cm³ deficit, no 3x3, 0 hulls.
- #11 at [112, 29]: 4 cells, 0.449 cm³ deficit, no 3x3, 0 hulls.
- #12 at [115, 30]: 86 cells, 12.535 cm³ deficit, no 3x3, 0 hulls.
- #13 at [124, 166]: 4 cells, 0.406 cm³ deficit, no 3x3, 0 hulls.
- #14 at [164, 165]: 4 cells, 1.284 cm³ deficit, no 3x3, 0 hulls.
- #15 at [165, 29]: 3 cells, 0.821 cm³ deficit, no 3x3, 0 hulls.
- #16 at [177, 159]: 4 cells, 0.704 cm³ deficit, no 3x3, 0 hulls.
- #17 at [182, 157]: 3 cells, 0.531 cm³ deficit, no 3x3, 0 hulls.
- #18 at [184, 39]: 1 cells, 0.238 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 963, 'max_short_mm': 18.2742, 'phantom_cells': 28, 'max_phantom_mm': 13.6757}; after {'missing': 0, 'short_cells': 10, 'max_short_mm': 18.2742, 'phantom_cells': 38, 'max_phantom_mm': 13.6757}.

- #1 at [16, 157]: 596 cells, 149.488 cm³ deficit, accepted, 2 hulls.
- #2 at [114, 189]: 9 cells, 1.616 cm³ deficit, no 3x3, 0 hulls.
- #3 at [124, 162]: 357 cells, 97.801 cm³ deficit, accepted, 1 hulls.
- #4 at [179, 176]: 1 cells, 0.457 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 41 convex hulls including 11 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
