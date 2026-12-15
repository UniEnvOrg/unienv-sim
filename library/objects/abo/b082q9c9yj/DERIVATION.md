# ABO B082Q9C9YJ: amazon brand – stone & beam troy upholstered sofa couch, ash gray

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

62 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 14 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 62 (budget 64). Lost through-rays and signed premature hits: 73 → 7. Baseline covered scan area 15.1849536 of 15.1849536 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,177,1,23,23,0,-0.08652752599999998,73,50,keep
fine1,177,0,25,24,0,-0.08652752599999998,50,27,keep
fine0,210,1,9,9,1,-0.6091798439999998,27,27,no_gain
fine1,241,0,9,9,2,0.8001487987499998,27,28,no_gain
fine1,248,0,9,9,2,0.8230101929999997,27,28,no_gain
fine1,255,span,9,9,2,0.8458715872499998,27,26,keep
fine0,210,1,9,52,1,-0.6091798439999998,26,26,no_gain
fine1,241,0,9,52,0,0.0,26,24,keep
fine0,210,1,30,26,1,-0.6091798439999998,24,23,keep
fine0,38,1,0,0,1,0.0,23,23,no_gain
fine0,39,1,0,0,1,0.20305994799999988,23,23,no_gain
fine0,40,1,0,0,1,0.40611989599999976,23,23,no_gain
fine0,41,1,0,0,1,0.6091798439999998,23,23,no_gain
fine1,249,span,10,55,2,0.8230101929999997,23,23,no_gain
fine1,249,span,30,56,2,0.8230101929999997,23,23,no_gain
fine1,255,0,30,56,2,0.8458715872499998,23,21,keep
fine1,227,1,12,10,2,0.7544260102499998,21,21,no_gain
fine1,234,1,12,10,2,0.7772874044999998,21,22,no_gain
fine1,241,1,12,10,2,0.8001487987499998,21,21,no_gain
fine1,183,1,25,48,0,-0.17305505199999996,21,19,keep
fine1,190,0,28,50,0,-0.17305505199999996,19,18,keep
fine1,183,0,6,6,2,0.6172576447499998,18,15,keep
fine0,35,1,51,42,1,-0.6091798439999998,15,15,no_gain
fine0,36,1,51,42,1,-0.40611989599999987,15,15,no_gain
fine1,242,1,17,14,2,0.8001487987499998,15,15,no_gain
fine1,183,1,9,8,2,0.6172576447499998,15,14,keep
fine1,249,span,34,58,2,0.8230101929999997,14,14,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 14, "before": 14, "block": [50, 52, 54, 56], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "axial", "hit": true, "initial": 0.13499476199999993, "k": 50, "miss": 0.0, "plane": -0.16220962699999997, "residual": 0.134994762, "u": 40}, {"axis": 0, "direction": "axial", "hit": true, "initial": 0.13499476199999993, "k": 52, "miss": 0.0, "plane": -0.16220962699999997, "residual": 0.134994762, "u": 42}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.19124076093259285, "k": 54, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427097, "u": 44}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.1912407609325939, "k": 56, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427097, "u": 46}], "decision": "no_gain", "n": 58, "ray": ["fine0", 37, "1"], "size": 62}
{"after": 14, "before": 14, "block": [0, 50, 54], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.09206307407756359, "k": 0, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 0}, {"axis": 1, "direction": "long", "hit": true, "initial": 0.13499476199999993, "k": 50, "miss": 0.0, "plane": 0.0, "residual": 0.134994762, "u": 40}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.1912417636261063, "k": 54, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427117, "u": 44}], "decision": "no_gain", "n": 58, "ray": ["fine0", 38, "1"], "size": 61}
{"after": 14, "before": 14, "block": [0, 50, 54], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.1965076612026596, "k": 0, "miss": 0.0, "plane": 0.20305994799999988, "residual": 0.0, "u": 0}, {"axis": 1, "direction": "long", "hit": true, "initial": 0.13499476199999993, "k": 50, "miss": 0.0, "plane": 0.20305994799999988, "residual": 0.134994762, "u": 40}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.1912417636261063, "k": 54, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427074, "u": 44}], "decision": "no_gain", "n": 58, "ray": ["fine0", 39, "1"], "size": 61}
{"after": 14, "before": 14, "block": [0, 50, 54], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.30095224832784734, "k": 0, "miss": 0.0, "plane": 0.40611989599999976, "residual": 0.0, "u": 0}, {"axis": 1, "direction": "long", "hit": true, "initial": 0.13499476199999993, "k": 50, "miss": 0.0, "plane": 0.40611989599999976, "residual": 0.134994762, "u": 40}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.1912417636261063, "k": 54, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427013, "u": 44}], "decision": "no_gain", "n": 58, "ray": ["fine0", 40, "1"], "size": 61}
{"after": 14, "before": 14, "block": [0, 50, 54], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.3372619283229422, "k": 0, "miss": 0.0, "plane": 0.6091798439999998, "residual": 0.0, "u": 0}, {"axis": 1, "direction": "long", "hit": true, "initial": 0.13499476199999993, "k": 50, "miss": 0.0, "plane": 0.6091798439999998, "residual": 0.134994762, "u": 40}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.1912417636261063, "k": 54, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031426953, "u": 44}], "decision": "no_gain", "n": 58, "ray": ["fine0", 41, "1"], "size": 61}
{"after": 12, "before": 14, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.2005768799385632, "k": 14, "miss": 0.0, "plane": 0.0, "residual": 0.139916078, "u": 10}], "decision": "keep", "n": 58, "ray": ["fine1", 227, "1"], "size": 59}
{"after": 9, "before": 12, "block": [12, 35], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": false, "initial": 0.12269038975023273, "k": 12, "miss": 0.0, "plane": 0.08652752599999995, "residual": 0.0, "u": 55}, {"axis": 0, "direction": "short", "hit": false, "initial": 0.026976256669126092, "k": 35, "miss": 0.0, "plane": 0.08652752599999995, "residual": 0.0, "u": 58}], "decision": "keep", "n": 59, "ray": ["fine1", 249, "span"], "size": 61}
{"after": 9, "before": 9, "block": [55, 59], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": true, "initial": 0.13499476199999993, "k": 55, "miss": 0.0, "plane": -0.6091798439999998, "residual": 0.134994762, "u": 42}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.19124176362610285, "k": 59, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427113, "u": 46}], "decision": "no_gain", "n": 61, "ray": ["fine0", 35, "1"], "size": 63}
{"after": 9, "before": 9, "block": [55, 59], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": true, "initial": 0.13499476199999993, "k": 55, "miss": 0.0, "plane": -0.40611989599999987, "residual": 0.134994762, "u": 42}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.19124176362610285, "k": 59, "miss": 0.0, "plane": 0.13716836549999997, "residual": 0.031427116, "u": 46}], "decision": "no_gain", "n": 61, "ray": ["fine0", 36, "1"], "size": 63}
{"after": 7, "before": 9, "block": [20], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.018713505253179497, "k": 20, "miss": 0.0, "plane": 0.8001487987499998, "residual": 0.0, "u": 14}], "decision": "keep", "n": 61, "ray": ["fine1", 241, "1"], "size": 62}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b082q981gl`. The render and geometry use this listing’s own scan.
