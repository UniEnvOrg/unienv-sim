# ABO B07QHYD4KD: amazon brand – stone & beam joanna contemporary tufted sofa couch with reversible cushions, heather grey

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 16.8958711 of 16.9015959 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qfp4zg4`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/37 patches, 9 hulls; skipped 0 without a hit and 36 with d>80 mm. Before {'missing': 0, 'short_cells': 27318, 'max_short_mm': 203.8162, 'phantom_cells': 0, 'max_phantom_mm': 2.763}; after {'missing': 0, 'short_cells': 5754, 'max_short_mm': 203.8162, 'phantom_cells': 42, 'max_phantom_mm': 9.0425}.

- #1 at [61, 271]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #2 at [62, 152]: 2 cells, 0.239 cm³ deficit, no 3x3, 0 hulls.
- #3 at [62, 272]: 11 cells, 10.678 cm³ deficit, no 3x3, 0 hulls.
- #4 at [62, 274]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [63, 41]: 7091 cells, 1283.026 cm³ deficit, accepted, 3 hulls.
- #6 at [63, 157]: 6092 cells, 1033.927 cm³ deficit, accepted, 1 hulls.
- #7 at [63, 254]: 1125 cells, 268.190 cm³ deficit, remaining budget, 0 hulls.
- #8 at [63, 274]: 5244 cells, 928.478 cm³ deficit, accepted, 1 hulls.
- #9 at [64, 288]: 3012 cells, 565.302 cm³ deficit, accepted, 4 hulls.
- #10 at [67, 142]: 2 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #11 at [68, 139]: 4 cells, 0.423 cm³ deficit, no 3x3, 0 hulls.
- #12 at [68, 258]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #13 at [69, 55]: 1780 cells, 260.413 cm³ deficit, remaining budget, 0 hulls.
- #14 at [69, 171]: 1828 cells, 266.275 cm³ deficit, remaining budget, 0 hulls.
- #15 at [69, 254]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #16 at [70, 364]: 2 cells, 0.213 cm³ deficit, no 3x3, 0 hulls.
- #17 at [73, 154]: 3 cells, 4.448 cm³ deficit, no 3x3, 0 hulls.
- #18 at [90, 272]: 19 cells, 10.478 cm³ deficit, no 3x3, 0 hulls.
- #19 at [91, 154]: 41 cells, 18.287 cm³ deficit, no 3x3, 0 hulls.
- #20 at [153, 40]: 12 cells, 1.937 cm³ deficit, no 3x3, 0 hulls.
- #21 at [165, 272]: 9 cells, 5.975 cm³ deficit, no 3x3, 0 hulls.
- #22 at [166, 39]: 2 cells, 0.306 cm³ deficit, no 3x3, 0 hulls.
- #23 at [171, 387]: 2 cells, 0.285 cm³ deficit, no 3x3, 0 hulls.
- #24 at [172, 282]: 907 cells, 156.591 cm³ deficit, remaining budget, 0 hulls.
- #25 at [174, 153]: 1 cells, 1.729 cm³ deficit, no 3x3, 0 hulls.
- #26 at [177, 276]: 16 cells, 1.959 cm³ deficit, remaining budget, 0 hulls.
- #27 at [179, 155]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #28 at [180, 43]: 4 cells, 0.473 cm³ deficit, no 3x3, 0 hulls.
- #29 at [180, 159]: 4 cells, 0.462 cm³ deficit, no 3x3, 0 hulls.
- #30 at [180, 273]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #31 at [184, 149]: 1 cells, 0.329 cm³ deficit, no 3x3, 0 hulls.
- #32 at [184, 266]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #33 at [184, 352]: 36 cells, 5.231 cm³ deficit, no 3x3, 0 hulls.
- #34 at [185, 48]: 11 cells, 1.508 cm³ deficit, no 3x3, 0 hulls.
- #35 at [185, 144]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #36 at [185, 163]: 12 cells, 1.586 cm³ deficit, no 3x3, 0 hulls.
- #37 at [185, 262]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 7 hulls; skipped 15 without a hit and 28 with d>80 mm. Before {'missing': 15, 'short_cells': 5128, 'max_short_mm': 88.1467, 'phantom_cells': 2332, 'max_phantom_mm': 60.3379}; after {'missing': 15, 'short_cells': 72, 'max_short_mm': 88.1467, 'phantom_cells': 2365, 'max_phantom_mm': 60.3379}.

- #1 at [156, 119]: 2557 cells, 696.729 cm³ deficit, accepted, 3 hulls.
- #2 at [157, 120]: 32 cells, 4.998 cm³ deficit, remaining budget, 0 hulls.
- #3 at [272, 166]: 8 cells, 15.225 cm³ deficit, no 3x3, 0 hulls.
- #4 at [274, 121]: 2499 cells, 636.306 cm³ deficit, accepted, 4 hulls.
- #5 at [384, 132]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.
- #6 at [385, 127]: 3 cells, 0.383 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
