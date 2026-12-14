# ABO B07VMLFZCD: marque amazon - movian morat - canapé 3 places, marron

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

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.8241130 of 14.8322843 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vpnyfj8`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 14 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 13/24 patches, 19 hulls; skipped 0 without a hit and 51 with d>80 mm. Before {'missing': 0, 'short_cells': 19724, 'max_short_mm': 165.7501, 'phantom_cells': 14, 'max_phantom_mm': 5.6965}; after {'missing': 0, 'short_cells': 378, 'max_short_mm': 165.7501, 'phantom_cells': 14, 'max_phantom_mm': 5.6965}.

- #1 at [56, 160]: 1 cells, 1.523 cm³ deficit, no 3x3, 0 hulls.
- #2 at [56, 282]: 1 cells, 1.719 cm³ deficit, no 3x3, 0 hulls.
- #3 at [58, 158]: 5 cells, 0.726 cm³ deficit, no 3x3, 0 hulls.
- #4 at [58, 278]: 752 cells, 277.575 cm³ deficit, accepted, 6 hulls.
- #5 at [59, 162]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #6 at [60, 42]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #7 at [60, 155]: 1127 cells, 279.149 cm³ deficit, accepted, 2 hulls.
- #8 at [60, 163]: 2 cells, 0.259 cm³ deficit, no 3x3, 0 hulls.
- #9 at [61, 287]: 2 cells, 0.224 cm³ deficit, no 3x3, 0 hulls.
- #10 at [64, 70]: 4605 cells, 629.859 cm³ deficit, accepted, 1 hulls.
- #11 at [64, 202]: 4471 cells, 566.317 cm³ deficit, accepted, 1 hulls.
- #12 at [64, 315]: 4293 cells, 547.658 cm³ deficit, accepted, 1 hulls.
- #13 at [70, 35]: 674 cells, 88.101 cm³ deficit, accepted, 1 hulls.
- #14 at [77, 290]: 146 cells, 15.196 cm³ deficit, accepted, 1 hulls.
- #15 at [100, 47]: 1391 cells, 171.000 cm³ deficit, accepted, 1 hulls.
- #16 at [100, 384]: 485 cells, 65.421 cm³ deficit, accepted, 1 hulls.
- #17 at [106, 173]: 757 cells, 89.135 cm³ deficit, accepted, 1 hulls.
- #18 at [115, 298]: 273 cells, 30.338 cm³ deficit, accepted, 1 hulls.
- #19 at [160, 170]: 208 cells, 25.156 cm³ deficit, accepted, 1 hulls.
- #20 at [171, 322]: 96 cells, 23.625 cm³ deficit, no 3x3, 0 hulls.
- #21 at [172, 276]: 3 cells, 0.323 cm³ deficit, no 3x3, 0 hulls.
- #22 at [174, 36]: 201 cells, 53.652 cm³ deficit, no 3x3, 0 hulls.
- #23 at [174, 200]: 141 cells, 35.025 cm³ deficit, accepted, 1 hulls.
- #24 at [176, 160]: 37 cells, 10.709 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 2 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 2958, 'max_short_mm': 53.394, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 2, 'short_cells': 15, 'max_short_mm': 53.394, 'phantom_cells': 0, 'max_phantom_mm': 0.9373}.

- #1 at [159, 137]: 15 cells, 13.596 cm³ deficit, no 3x3, 0 hulls.
- #2 at [161, 100]: 2595 cells, 487.873 cm³ deficit, accepted, 1 hulls.
- #3 at [163, 153]: 348 cells, 85.309 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 35 convex hulls including 21 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
