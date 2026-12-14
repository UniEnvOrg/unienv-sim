# ABO B07QGSZD1Z: tan leather sofa with a channelled back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

13 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 13 → 13 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 11.5186554 of 11.5186554 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qcmb7lv`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 13 unchanged existing pieces + 22 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/25 patches, 7 hulls; skipped 41 without a hit and 15 with d>80 mm. Before {'missing': 41, 'short_cells': 11725, 'max_short_mm': 133.4308, 'phantom_cells': 199, 'max_phantom_mm': 54.3474}; after {'missing': 41, 'short_cells': 212, 'max_short_mm': 133.4308, 'phantom_cells': 199, 'max_phantom_mm': 54.3474}.

- #1 at [59, 27]: 42 cells, 14.612 cm³ deficit, accepted, 2 hulls.
- #2 at [60, 334]: 10 cells, 7.044 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 216]: 1 cells, 0.168 cm³ deficit, no 3x3, 0 hulls.
- #4 at [61, 231]: 2 cells, 0.381 cm³ deficit, no 3x3, 0 hulls.
- #5 at [61, 242]: 2 cells, 0.483 cm³ deficit, no 3x3, 0 hulls.
- #6 at [61, 257]: 3 cells, 0.657 cm³ deficit, no 3x3, 0 hulls.
- #7 at [61, 266]: 4 cells, 0.678 cm³ deficit, no 3x3, 0 hulls.
- #8 at [61, 282]: 9 cells, 1.681 cm³ deficit, no 3x3, 0 hulls.
- #9 at [61, 291]: 46 cells, 9.831 cm³ deficit, no 3x3, 0 hulls.
- #10 at [62, 57]: 21 cells, 3.006 cm³ deficit, no 3x3, 0 hulls.
- #11 at [62, 84]: 3 cells, 0.304 cm³ deficit, no 3x3, 0 hulls.
- #12 at [62, 88]: 12 cells, 1.809 cm³ deficit, no 3x3, 0 hulls.
- #13 at [62, 115]: 7 cells, 1.200 cm³ deficit, no 3x3, 0 hulls.
- #14 at [62, 142]: 6 cells, 1.028 cm³ deficit, no 3x3, 0 hulls.
- #15 at [62, 168]: 6 cells, 0.962 cm³ deficit, no 3x3, 0 hulls.
- #16 at [62, 195]: 5 cells, 0.727 cm³ deficit, no 3x3, 0 hulls.
- #17 at [62, 222]: 4 cells, 0.587 cm³ deficit, no 3x3, 0 hulls.
- #18 at [62, 248]: 5 cells, 0.660 cm³ deficit, no 3x3, 0 hulls.
- #19 at [62, 275]: 4 cells, 0.536 cm³ deficit, no 3x3, 0 hulls.
- #20 at [64, 331]: 854 cells, 139.389 cm³ deficit, accepted, 1 hulls.
- #21 at [68, 299]: 47 cells, 4.877 cm³ deficit, no 3x3, 0 hulls.
- #22 at [74, 27]: 1828 cells, 267.604 cm³ deficit, accepted, 1 hulls.
- #23 at [86, 113]: 4469 cells, 542.242 cm³ deficit, accepted, 1 hulls.
- #24 at [103, 67]: 2830 cells, 333.716 cm³ deficit, accepted, 1 hulls.
- #25 at [190, 63]: 1490 cells, 316.425 cm³ deficit, accepted, 1 hulls.
back: 8/12 patches, 15 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 9632, 'max_short_mm': 74.9266, 'phantom_cells': 1052, 'max_phantom_mm': 14.9633}; after {'missing': 5, 'short_cells': 21, 'max_short_mm': 4.6942, 'phantom_cells': 1052, 'max_phantom_mm': 14.9633}.

- #1 at [27, 109]: 6110 cells, 2156.151 cm³ deficit, accepted, 8 hulls.
- #2 at [37, 117]: 15 cells, 1.658 cm³ deficit, accepted, 1 hulls.
- #3 at [62, 117]: 13 cells, 1.403 cm³ deficit, no 3x3, 0 hulls.
- #4 at [90, 117]: 6 cells, 0.624 cm³ deficit, no 3x3, 0 hulls.
- #5 at [118, 117]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #6 at [118, 127]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #7 at [239, 116]: 852 cells, 151.733 cm³ deficit, accepted, 1 hulls.
- #8 at [265, 116]: 849 cells, 156.068 cm³ deficit, accepted, 1 hulls.
- #9 at [292, 115]: 723 cells, 151.042 cm³ deficit, accepted, 1 hulls.
- #10 at [292, 157]: 94 cells, 16.759 cm³ deficit, accepted, 1 hulls.
- #11 at [318, 109]: 893 cells, 324.660 cm³ deficit, accepted, 1 hulls.
- #12 at [318, 158]: 75 cells, 13.707 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 35 convex hulls including 22 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy ottoman remapped to sofa: two-place seat with a full channelled back. Seat and back maps.
