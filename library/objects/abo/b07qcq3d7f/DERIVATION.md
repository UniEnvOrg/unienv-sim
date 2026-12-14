# ABO B07QCQ3D7F: amazon brand – rivet julian mid-century barstools, set of 2, grey

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 19 → 13. Baseline covered scan area 0.8727258 of 0.8731304 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth+x,15474,early,1,1,2,0.4999794812448132,927,517,keep
depth-y,21048,early,7,6,2,0.6832388926970953,237,89,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +x early 108.61 cm² (6.743%), -y early 35.57 cm² (6.117%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b075yp394b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 50 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/6 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 224, 'max_short_mm': 37.8791, 'phantom_cells': 259, 'max_phantom_mm': 33.3871}; after {'missing': 0, 'short_cells': 96, 'max_short_mm': 37.8791, 'phantom_cells': 259, 'max_phantom_mm': 33.3871}.

- #1 at [26, 85]: 16 cells, 5.180 cm³ deficit, no 3x3, 0 hulls.
- #2 at [38, 11]: 8 cells, 1.238 cm³ deficit, no 3x3, 0 hulls.
- #3 at [41, 85]: 28 cells, 4.200 cm³ deficit, no 3x3, 0 hulls.
- #4 at [46, 10]: 128 cells, 24.068 cm³ deficit, accepted, 1 hulls.
- #5 at [58, 85]: 43 cells, 8.034 cm³ deficit, no 3x3, 0 hulls.
- #6 at [91, 83]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
back: 0/5 patches, 0 hulls; skipped 9 without a hit and 0 with d>80 mm. Before {'missing': 9, 'short_cells': 13, 'max_short_mm': 5.7807, 'phantom_cells': 254, 'max_phantom_mm': 6.9053}; after {'missing': 9, 'short_cells': 13, 'max_short_mm': 5.7807, 'phantom_cells': 254, 'max_phantom_mm': 6.9053}.

- #1 at [12, 187]: 5 cells, 0.576 cm³ deficit, no 3x3, 0 hulls.
- #2 at [33, 191]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [34, 172]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #4 at [64, 172]: 4 cells, 0.431 cm³ deficit, no 3x3, 0 hulls.
- #5 at [84, 188]: 2 cells, 0.245 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 51 convex hulls including 1 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
