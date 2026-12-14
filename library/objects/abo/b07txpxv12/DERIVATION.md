# ABO B07TXPXV12: amazon brand – rivet decatur modern kitchen counter-height stool, hemp

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 39 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 46 → 48 (budget 64). Lost through-rays and signed premature hits: 32 → 20. Baseline covered scan area 1.5552003 of 1.5552003 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-y,895,early,11,11,0,-0.0834146808510638,1026,693,keep
depth+y,944,early,13,12,0,0.11121957446808506,522,188,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -y early 78.79 cm² (6.144%), +y early 78.48 cm² (6.120%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b07tsd3dyp`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/11 patches, 11 hulls; skipped 50 without a hit and 0 with d>80 mm. Before {'missing': 50, 'short_cells': 1607, 'max_short_mm': 34.7619, 'phantom_cells': 45, 'max_phantom_mm': 5.299}; after {'missing': 50, 'short_cells': 81, 'max_short_mm': 7.2367, 'phantom_cells': 49, 'max_phantom_mm': 5.299}.

- #1 at [31, 1]: 59 cells, 9.595 cm³ deficit, accepted, 1 hulls.
- #2 at [31, 74]: 476 cells, 87.546 cm³ deficit, accepted, 4 hulls.
- #3 at [33, 6]: 7 cells, 1.157 cm³ deficit, no 3x3, 0 hulls.
- #4 at [34, 13]: 61 cells, 8.618 cm³ deficit, no 3x3, 0 hulls.
- #5 at [48, 32]: 332 cells, 44.276 cm³ deficit, accepted, 1 hulls.
- #6 at [51, 5]: 4 cells, 0.414 cm³ deficit, no 3x3, 0 hulls.
- #7 at [62, 1]: 48 cells, 6.126 cm³ deficit, accepted, 1 hulls.
- #8 at [65, 44]: 114 cells, 12.759 cm³ deficit, accepted, 1 hulls.
- #9 at [79, 0]: 127 cells, 26.190 cm³ deficit, accepted, 2 hulls.
- #10 at [104, 11]: 370 cells, 65.657 cm³ deficit, accepted, 1 hulls.
- #11 at [108, 4]: 9 cells, 1.093 cm³ deficit, no 3x3, 0 hulls.
back: 3/6 patches, 5 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 2460, 'max_short_mm': 18.7522, 'phantom_cells': 10, 'max_phantom_mm': 4.5832}; after {'missing': 4, 'short_cells': 13, 'max_short_mm': 6.0536, 'phantom_cells': 10, 'max_phantom_mm': 4.5832}.

- #1 at [1, 139]: 1841 cells, 395.619 cm³ deficit, accepted, 3 hulls.
- #2 at [2, 139]: 71 cells, 10.605 cm³ deficit, accepted, 1 hulls.
- #3 at [15, 144]: 532 cells, 89.882 cm³ deficit, accepted, 1 hulls.
- #4 at [46, 176]: 3 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.
- #5 at [88, 174]: 12 cells, 1.360 cm³ deficit, no 3x3, 0 hulls.
- #6 at [88, 183]: 1 cells, 0.151 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
