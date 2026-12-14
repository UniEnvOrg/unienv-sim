# ABO B07QGSZ4LN: amazon brand – ravenna home margaret modern living room chair, light grey

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 28 → 30 (budget 64). Lost through-rays and signed premature hits: 111 → 24. Baseline covered scan area 5.2634801 of 5.2775280 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,4,4,0,-0.10642623459999997,111,111,no_gain
coarse1,44,span,4,4,0,-0.0532131173,111,111,no_gain
coarse1,45,span,4,4,0,0.0,111,111,no_gain
coarse1,46,span,4,4,0,0.053213117299999946,111,111,no_gain
coarse1,47,span,4,4,0,0.10642623459999995,111,111,no_gain
coarse1,48,span,4,4,0,0.15963935189999995,111,111,no_gain
fine1,177,span,4,4,0,-0.07601873899999999,111,111,no_gain
fine1,179,span,4,4,0,0.07601873899999996,111,111,no_gain
fine1,180,span,4,4,0,0.15203747799999992,111,111,no_gain
fine1,181,span,4,4,0,0.22805621699999992,111,111,no_gain
coarse1,43,span,3,3,0,-0.10642623459999997,111,111,no_gain
coarse1,44,span,3,3,0,-0.0532131173,111,111,no_gain
coarse1,45,span,3,3,0,0.0,111,111,no_gain
coarse1,46,span,3,3,0,0.053213117299999946,111,111,no_gain
coarse1,47,span,3,3,0,0.10642623459999995,111,111,no_gain
coarse1,48,span,3,3,0,0.15963935189999995,111,111,no_gain
fine1,177,span,3,3,0,-0.07601873899999999,111,111,no_gain
fine1,179,span,3,3,0,0.07601873899999996,111,111,no_gain
fine1,180,span,3,3,0,0.15203747799999992,111,111,no_gain
fine1,181,span,3,3,0,0.22805621699999992,111,111,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 24, "before": 111, "block": [3, 4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": false, "initial": 0.061926578644615815, "k": 3, "miss": 0.0, "plane": 0.6695969759999998, "residual": 0.0, "u": 3}, {"axis": 2, "direction": "short", "hit": false, "initial": 0.062131964023031325, "k": 4, "miss": 0.0, "plane": 0.6695969759999998, "residual": 0.0, "u": 4}], "decision": "keep", "n": 28, "ray": ["coarse1", 43, "span"], "size": 30}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qbmqh47`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 30 unchanged existing pieces + 29 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/10 patches, 22 hulls; skipped 6 without a hit and 53 with d>80 mm. Before {'missing': 6, 'short_cells': 1514, 'max_short_mm': 163.0954, 'phantom_cells': 33, 'max_phantom_mm': 57.7807}; after {'missing': 6, 'short_cells': 84, 'max_short_mm': 163.0954, 'phantom_cells': 33, 'max_phantom_mm': 57.7807}.

- #1 at [46, 15]: 595 cells, 358.475 cm³ deficit, accepted, 19 hulls.
- #2 at [55, 120]: 218 cells, 38.183 cm³ deficit, accepted, 1 hulls.
- #3 at [65, 76]: 63 cells, 6.407 cm³ deficit, accepted, 1 hulls.
- #4 at [125, 14]: 7 cells, 1.433 cm³ deficit, no 3x3, 0 hulls.
- #5 at [140, 13]: 2 cells, 0.255 cm³ deficit, no 3x3, 0 hulls.
- #6 at [145, 12]: 6 cells, 1.918 cm³ deficit, no 3x3, 0 hulls.
- #7 at [145, 16]: 536 cells, 194.939 cm³ deficit, accepted, 1 hulls.
- #8 at [147, 141]: 1 cells, 0.736 cm³ deficit, no 3x3, 0 hulls.
- #9 at [148, 1]: 16 cells, 17.277 cm³ deficit, no 3x3, 0 hulls.
- #10 at [148, 131]: 17 cells, 18.103 cm³ deficit, no 3x3, 0 hulls.
back: 7/15 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 889, 'max_short_mm': 14.9003, 'phantom_cells': 3675, 'max_phantom_mm': 30.8177}; after {'missing': 0, 'short_cells': 35, 'max_short_mm': 7.2676, 'phantom_cells': 3675, 'max_phantom_mm': 30.8177}.

- #1 at [20, 103]: 2 cells, 0.219 cm³ deficit, no 3x3, 0 hulls.
- #2 at [20, 128]: 148 cells, 27.369 cm³ deficit, accepted, 1 hulls.
- #3 at [21, 105]: 2 cells, 0.228 cm³ deficit, no 3x3, 0 hulls.
- #4 at [21, 176]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #5 at [22, 164]: 3 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #6 at [25, 162]: 45 cells, 5.117 cm³ deficit, accepted, 1 hulls.
- #7 at [33, 137]: 48 cells, 5.683 cm³ deficit, accepted, 1 hulls.
- #8 at [40, 151]: 250 cells, 48.749 cm³ deficit, accepted, 1 hulls.
- #9 at [43, 176]: 4 cells, 0.570 cm³ deficit, no 3x3, 0 hulls.
- #10 at [52, 176]: 2 cells, 0.283 cm³ deficit, no 3x3, 0 hulls.
- #11 at [64, 152]: 183 cells, 33.331 cm³ deficit, accepted, 1 hulls.
- #12 at [87, 154]: 124 cells, 20.167 cm³ deficit, accepted, 1 hulls.
- #13 at [105, 173]: 56 cells, 11.798 cm³ deficit, accepted, 1 hulls.
- #14 at [118, 137]: 7 cells, 0.810 cm³ deficit, no 3x3, 0 hulls.
- #15 at [121, 136]: 14 cells, 1.891 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 59 convex hulls including 29 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
