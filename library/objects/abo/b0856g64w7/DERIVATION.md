# ABO B0856G64W7: amazonbasics curved back dining chair - set of 2, dark grey, premium plastic

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

62 bounded convex pieces. Connected components subdivided by 37 axis-aligned cuts chosen to reduce excess hull volume; then 14 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 62 (budget 64). Lost through-rays and signed premature hits: 80 → 6. Baseline covered scan area 0.8215249 of 0.8215249 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,48,span,0,0,0,0.1105651218,80,80,no_gain
coarse1,49,span,0,0,0,0.1474201624,80,80,no_gain
coarse1,50,span,0,0,0,0.184275203,80,80,no_gain
fine1,201,span,0,0,0,0.10530011599999997,80,80,no_gain
fine1,202,span,0,0,0,0.157950174,80,80,no_gain
fine1,206,span,0,0,0,0.0,80,80,no_gain
fine1,207,span,0,0,0,0.052650057999999986,80,80,no_gain
fine1,155,span,4,4,0,-0.105300116,80,71,keep
fine0,231,span,8,7,2,0.6468340199999998,71,68,keep
fine1,167,span,3,3,2,0.45658871999999984,68,65,keep
fine0,237,0,13,10,2,0.6468340199999998,65,64,keep
fine1,139,0,2,2,2,0.3804905999999999,64,62,keep
fine0,238,span,11,51,2,0.6658585499999998,62,59,keep
fine0,244,span,16,55,2,0.6658585499999998,59,56,keep
coarse1,50,span,9,6,2,0.5479064639999999,56,56,no_gain
fine1,202,1,9,6,2,0.5517113699999998,56,56,no_gain
fine1,167,0,20,13,2,0.45658871999999984,56,54,keep
fine0,70,0,39,31,2,0.2092698299999999,54,52,keep
fine1,146,0,3,57,0,0.157950174,52,51,keep
depth-y,18053,early,1,73,0,0.14159674689393947,1000,809,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 51, "before": 51, "block": [0], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.027233324427992617, "k": 0, "miss": 0.0, "plane": 0.1105651218, "residual": 0.021866845, "u": 0}], "decision": "no_gain", "n": 58, "ray": ["coarse1", 48, "span"], "size": 59}
{"after": 51, "before": 51, "block": [0], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.027414613719403527, "k": 0, "miss": 0.0, "plane": 0.1474201624, "residual": 0.022598306, "u": 0}], "decision": "no_gain", "n": 58, "ray": ["coarse1", 49, "span"], "size": 59}
{"after": 51, "before": 51, "block": [0, 10], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.02709425056764679, "k": 0, "miss": 0.0, "plane": 0.184275203, "residual": 0.022688833, "u": 0}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.024482608673191075, "k": 10, "miss": 0.0, "plane": 0.5479064639999999, "residual": 0.0, "u": 6}], "decision": "no_gain", "n": 58, "ray": ["coarse1", 50, "span"], "size": 60}
{"after": 51, "before": 51, "block": [0], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.02757727335947264, "k": 0, "miss": 0.0, "plane": 0.10530011599999997, "residual": 0.022150121, "u": 0}], "decision": "no_gain", "n": 58, "ray": ["fine1", 201, "span"], "size": 59}
{"after": 51, "before": 51, "block": [0], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.027576306186474213, "k": 0, "miss": 0.0, "plane": 0.157950174, "residual": 0.022863804, "u": 0}], "decision": "no_gain", "n": 58, "ray": ["fine1", 202, "span"], "size": 59}
{"after": 51, "before": 51, "block": [0, 10], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.027576306186474213, "k": 0, "miss": 0.0, "plane": 0.157950174, "residual": 0.022863804, "u": 0}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.016051131470567692, "k": 10, "miss": 0.0, "plane": 0.5517113699999998, "residual": 0.0, "u": 6}], "decision": "no_gain", "n": 58, "ray": ["fine1", 202, "0"], "size": 60}
{"after": 45, "before": 51, "block": [0], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.026709053336761837, "k": 0, "miss": 0.0, "plane": 0.5707358999999999, "residual": 0.010643723, "u": 0}], "decision": "keep", "n": 58, "ray": ["fine1", 206, "span"], "size": 59}
{"after": 12, "before": 45, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.010643723243589462, "k": 0, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 68}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.010643723243589254, "k": 1, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 69}], "decision": "keep", "n": 59, "ray": ["fine1", 206, "0"], "size": 61}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -y early 157.01 cm² (17.902%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b0856fp72n`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 62 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/4 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 42, 'max_short_mm': 19.5448, 'phantom_cells': 31, 'max_phantom_mm': 21.6382}; after {'missing': 0, 'short_cells': 42, 'max_short_mm': 19.5448, 'phantom_cells': 31, 'max_phantom_mm': 21.6382}.

- #1 at [101, 31]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #2 at [101, 80]: 1 cells, 0.158 cm³ deficit, no 3x3, 0 hulls.
- #3 at [102, 75]: 1 cells, 0.135 cm³ deficit, no 3x3, 0 hulls.
- #4 at [103, 44]: 39 cells, 11.014 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 3, 'max_short_mm': 4.3288, 'phantom_cells': 372, 'max_phantom_mm': 21.6661}; after {'missing': 1, 'short_cells': 3, 'max_short_mm': 4.3288, 'phantom_cells': 372, 'max_phantom_mm': 21.6661}.

- #1 at [26, 116]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #2 at [67, 146]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #3 at [83, 144]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 62 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
