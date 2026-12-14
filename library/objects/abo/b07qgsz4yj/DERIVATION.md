# ABO B07QGSZ4YJ: dark teal round armless chair with a back cutout

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 41 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 126 → 23. Baseline covered scan area 3.3003204 of 3.3003204 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,42,span,23,23,2,0.5122560888,126,105,keep
fine0,197,1,24,49,1,-0.13680722799999998,105,38,keep
coarse1,39,span,1,1,2,0.5122560888,38,23,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qcmbcxj`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 51 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/16 patches, 6 hulls; skipped 41 without a hit and 3 with d>80 mm. Before {'missing': 41, 'short_cells': 5149, 'max_short_mm': 91.4985, 'phantom_cells': 145, 'max_phantom_mm': 286.4486}; after {'missing': 41, 'short_cells': 27, 'max_short_mm': 91.4985, 'phantom_cells': 161, 'max_phantom_mm': 286.4486}.

- #1 at [33, 29]: 871 cells, 152.109 cm³ deficit, accepted, 1 hulls.
- #2 at [48, 4]: 693 cells, 115.829 cm³ deficit, accepted, 2 hulls.
- #3 at [48, 90]: 129 cells, 18.108 cm³ deficit, accepted, 1 hulls.
- #4 at [52, 4]: 3439 cells, 753.177 cm³ deficit, accepted, 2 hulls.
- #5 at [66, 0]: 3 cells, 5.348 cm³ deficit, no 3x3, 0 hulls.
- #6 at [93, 128]: 1 cells, 0.155 cm³ deficit, no 3x3, 0 hulls.
- #7 at [99, 125]: 1 cells, 1.818 cm³ deficit, no 3x3, 0 hulls.
- #8 at [102, 123]: 1 cells, 1.827 cm³ deficit, no 3x3, 0 hulls.
- #9 at [111, 115]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #10 at [112, 114]: 1 cells, 1.837 cm³ deficit, no 3x3, 0 hulls.
- #11 at [113, 113]: 1 cells, 1.835 cm³ deficit, no 3x3, 0 hulls.
- #12 at [115, 110]: 1 cells, 1.827 cm³ deficit, no 3x3, 0 hulls.
- #13 at [116, 109]: 1 cells, 1.824 cm³ deficit, no 3x3, 0 hulls.
- #14 at [117, 107]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #15 at [118, 106]: 1 cells, 0.207 cm³ deficit, no 3x3, 0 hulls.
- #16 at [120, 103]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
back: 1/6 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 47, 'max_short_mm': 28.8683, 'phantom_cells': 706, 'max_phantom_mm': 55.6625}; after {'missing': 0, 'short_cells': 32, 'max_short_mm': 28.8683, 'phantom_cells': 706, 'max_phantom_mm': 55.6625}.

- #1 at [38, 131]: 15 cells, 2.102 cm³ deficit, accepted, 1 hulls.
- #2 at [40, 112]: 1 cells, 0.722 cm³ deficit, no 3x3, 0 hulls.
- #3 at [40, 114]: 10 cells, 4.564 cm³ deficit, no 3x3, 0 hulls.
- #4 at [49, 112]: 4 cells, 0.426 cm³ deficit, no 3x3, 0 hulls.
- #5 at [66, 113]: 10 cells, 1.217 cm³ deficit, no 3x3, 0 hulls.
- #6 at [100, 112]: 7 cells, 1.114 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 58 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
