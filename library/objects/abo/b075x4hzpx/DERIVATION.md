# ABO B075X4HZPX: amazon brand – stone & beam leila tufted sofa, latte

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 95 → 0. Baseline covered scan area 11.7602505 of 11.7856532 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,217,0,22,22,0,-0.670638192,95,94,keep
fine1,169,0,35,34,0,-0.447092128,94,94,no_gain
fine1,172,0,35,34,0,0.22354606399999993,94,93,keep
fine1,173,0,18,18,0,0.44709212799999987,93,93,no_gain
fine1,177,0,18,18,0,-0.223546064,93,93,no_gain
fine1,178,0,18,18,0,0.0,93,93,no_gain
fine1,179,0,18,18,0,0.22354606399999993,93,93,no_gain
fine1,190,0,18,18,0,-0.447092128,93,93,no_gain
fine1,195,0,18,18,0,0.670638192,93,93,no_gain
fine1,203,0,18,18,0,-0.670638192,93,93,no_gain
fine1,169,0,35,50,0,-0.447092128,93,93,no_gain
fine1,175,0,35,50,0,-0.670638192,93,93,no_gain
fine1,261,0,35,50,0,-0.223546064,93,93,no_gain
fine1,244,0,23,49,0,0.670638192,93,93,no_gain
fine1,250,0,23,49,0,0.44709212799999987,93,93,no_gain
fine1,256,0,23,49,0,0.22354606399999993,93,93,no_gain
fine1,262,0,23,49,0,0.0,93,93,no_gain
fine1,181,0,36,51,0,0.670638192,93,93,no_gain
depth+z,71107,early,18,54,1,0.1355374366812227,18610,16037,keep
depth+z,70591,early,25,48,1,0.13155104148471614,15814,15497,keep
depth+z,67231,early,43,70,1,0.1036462751091703,15529,11655,keep
depth-y,59452,early,21,61,0,0.8033686674999998,9185,6617,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 83, "before": 93, "block": [18, 35], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.41737204719861987, "k": 18, "miss": 0.0, "plane": -0.447092128, "residual": 0.0, "u": 18}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.7977376770551983, "k": 35, "miss": 0.0, "plane": 0.49235500624999995, "residual": 0.394283836, "u": 50}], "decision": "keep", "n": 50, "ray": ["fine1", 169, "0"], "size": 52}
{"after": 52, "before": 83, "block": [19, 24, 38], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.10984391215907363, "k": 19, "miss": 0.0, "plane": 0.44709212799999987, "residual": 0.0, "u": 55}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.04332265119515716, "k": 24, "miss": 0.0, "plane": 0.44709212799999987, "residual": 0.0, "u": 49}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.687866522396158, "k": 38, "miss": 0.0, "plane": 0.49235500624999995, "residual": 0.199842807, "u": 51}], "decision": "keep", "n": 52, "ray": ["fine1", 173, "0"], "size": 55}
{"after": 26, "before": 52, "block": [38, 39], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.39428383485532825, "k": 38, "miss": 0.0, "plane": -0.447092128, "residual": 0.0, "u": 52}, {"axis": 0, "direction": "long", "hit": true, "initial": 0.39109532823697657, "k": 39, "miss": 0.0, "plane": -0.447092128, "residual": 0.0, "u": 53}], "decision": "keep", "n": 55, "ray": ["fine1", 169, "0"], "size": 57}
{"after": 16, "before": 26, "block": [43], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.40530431783010046, "k": 43, "miss": 0.0, "plane": 0.670638192, "residual": 0.005340494, "u": 57}], "decision": "keep", "n": 57, "ray": ["fine1", 181, "0"], "size": 58}
{"after": 13, "before": 16, "block": [26], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.0214340715196919, "k": 26, "miss": 0.0, "plane": 0.670638192, "residual": 0.0, "u": 59}], "decision": "keep", "n": 58, "ray": ["fine1", 216, "0"], "size": 59}
{"after": 9, "before": 13, "block": [41], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.3082350595306216, "k": 41, "miss": 0.0, "plane": -0.670638192, "residual": 0.032844031, "u": 62}], "decision": "keep", "n": 59, "ray": ["fine1", 210, "0"], "size": 60}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 895.97 cm² (4.453%), -y early 856.86 cm² (5.713%), -y early 855.74 cm² (5.706%), +z early 850.11 cm² (4.225%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07pc11rs2`. The render and geometry use this listing’s own scan.
