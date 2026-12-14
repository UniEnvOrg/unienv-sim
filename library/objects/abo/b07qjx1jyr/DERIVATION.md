# ABO B07QJX1JYR: dark grey fabric armchair with a cross base

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 23 → 27 (budget 64). Lost through-rays and signed premature hits: 51 → 10. Baseline covered scan area 2.5140189 of 2.5140189 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,140,1,3,3,1,-0.21183737999999996,51,39,keep
fine0,152,1,4,24,1,0.14122491999999995,39,26,keep
fine0,155,1,4,25,1,-0.14122491999999998,26,13,keep
fine0,153,1,6,26,2,0.4464950819999998,13,13,no_gain
fine0,160,1,6,26,2,0.46679031299999985,13,13,no_gain
fine0,167,1,6,26,2,0.4870855439999998,13,13,no_gain
fine0,174,1,6,26,2,0.5073807749999999,13,13,no_gain
fine0,181,1,6,26,2,0.5276760059999999,13,13,no_gain
fine0,188,1,6,26,2,0.5479712369999998,13,13,no_gain
fine0,195,span,17,14,2,0.5682664679999998,13,10,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qbmqb3x`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 27 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/18 patches, 7 hulls; skipped 2 without a hit and 18 with d>80 mm. Before {'missing': 2, 'short_cells': 3873, 'max_short_mm': 151.1682, 'phantom_cells': 683, 'max_phantom_mm': 116.9005}; after {'missing': 2, 'short_cells': 67, 'max_short_mm': 151.1682, 'phantom_cells': 683, 'max_phantom_mm': 116.9005}.

- #1 at [41, 42]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #2 at [41, 98]: 4 cells, 0.415 cm³ deficit, no 3x3, 0 hulls.
- #3 at [42, 100]: 1 cells, 1.522 cm³ deficit, no 3x3, 0 hulls.
- #4 at [45, 99]: 4 cells, 6.202 cm³ deficit, no 3x3, 0 hulls.
- #5 at [48, 39]: 21 cells, 3.252 cm³ deficit, no 3x3, 0 hulls.
- #6 at [48, 53]: 1108 cells, 148.051 cm³ deficit, accepted, 1 hulls.
- #7 at [64, 26]: 2 cells, 3.050 cm³ deficit, no 3x3, 0 hulls.
- #8 at [66, 33]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #9 at [68, 24]: 260 cells, 61.885 cm³ deficit, accepted, 4 hulls.
- #10 at [70, 35]: 88 cells, 9.394 cm³ deficit, accepted, 1 hulls.
- #11 at [70, 29]: 2347 cells, 518.836 cm³ deficit, accepted, 1 hulls.
- #12 at [124, 23]: 4 cells, 0.551 cm³ deficit, no 3x3, 0 hulls.
- #13 at [128, 22]: 3 cells, 0.411 cm³ deficit, no 3x3, 0 hulls.
- #14 at [131, 21]: 2 cells, 0.245 cm³ deficit, no 3x3, 0 hulls.
- #15 at [132, 120]: 2 cells, 0.307 cm³ deficit, no 3x3, 0 hulls.
- #16 at [134, 121]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #17 at [135, 18]: 4 cells, 0.745 cm³ deficit, no 3x3, 0 hulls.
- #18 at [137, 23]: 2 cells, 1.049 cm³ deficit, no 3x3, 0 hulls.
back: 6/12 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 635, 'max_short_mm': 11.8734, 'phantom_cells': 318, 'max_phantom_mm': 7.0507}; after {'missing': 0, 'short_cells': 35, 'max_short_mm': 11.7968, 'phantom_cells': 318, 'max_phantom_mm': 7.0507}.

- #1 at [20, 157]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #2 at [22, 118]: 2 cells, 0.216 cm³ deficit, no 3x3, 0 hulls.
- #3 at [70, 159]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #4 at [81, 157]: 62 cells, 10.815 cm³ deficit, accepted, 1 hulls.
- #5 at [83, 142]: 30 cells, 3.280 cm³ deficit, accepted, 1 hulls.
- #6 at [94, 114]: 27 cells, 5.537 cm³ deficit, no 3x3, 0 hulls.
- #7 at [94, 133]: 359 cells, 47.265 cm³ deficit, accepted, 1 hulls.
- #8 at [109, 118]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #9 at [110, 119]: 37 cells, 4.125 cm³ deficit, accepted, 1 hulls.
- #10 at [112, 154]: 31 cells, 4.466 cm³ deficit, accepted, 1 hulls.
- #11 at [117, 118]: 3 cells, 0.401 cm³ deficit, no 3x3, 0 hulls.
- #12 at [123, 130]: 81 cells, 12.313 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 40 convex hulls including 13 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy department label “home furniture and decor” narrowed to armchair by visual review: one seat, raised back and substantial arms.
