# ABO B07HSJSH7G: amazon brand – stone & beam industrial rolling bar cart, natural and black

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 10 axis-aligned cuts chosen to reduce excess hull volume; then 17 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 42 → 59 (budget 64). Lost through-rays and signed premature hits: 568 → 0. Baseline covered scan area 1.8287656 of 1.8380050 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,70,0,34,34,2,0.29710340825,568,568,no_gain
fine0,77,0,34,34,2,0.324112809,568,568,no_gain
fine0,91,0,34,34,2,0.3781316105,568,568,no_gain
fine0,98,0,34,34,2,0.40514101125,568,568,no_gain
fine0,105,0,34,34,2,0.432150412,568,568,no_gain
fine0,112,0,34,34,2,0.45915981275,568,568,no_gain
fine0,119,0,34,34,2,0.48616921350000003,568,568,no_gain
fine0,126,0,34,34,2,0.51317861425,568,568,no_gain
fine0,133,0,34,34,2,0.540188015,568,568,no_gain
fine0,140,0,34,34,2,0.5671974157499999,568,568,no_gain
fine0,147,0,34,34,2,0.5942068165,568,568,no_gain
fine0,154,0,34,34,2,0.62121621725,568,568,no_gain
fine0,168,0,34,34,2,0.67523501875,568,568,no_gain
fine0,175,0,34,34,2,0.7022444195,568,568,no_gain
fine0,182,0,34,34,2,0.72925382025,568,568,no_gain
fine0,189,0,34,34,2,0.756263221,568,568,no_gain
fine0,196,0,34,34,2,0.78327262175,568,568,no_gain
fine0,203,0,34,34,2,0.8102820225,568,568,no_gain
fine0,210,0,34,34,2,0.8372914232499999,568,568,no_gain
fine0,217,0,34,34,2,0.864300824,568,568,no_gain
fine0,224,0,34,34,2,0.89131022475,568,568,no_gain
fine0,231,0,34,34,2,0.9183196255,568,568,no_gain
fine0,245,0,34,34,2,0.972338427,568,568,no_gain
fine0,252,0,34,34,2,0.99934782775,568,568,no_gain
fine0,259,0,34,34,2,1.0263572285,568,568,no_gain
fine0,266,0,34,34,2,1.05336662925,568,568,no_gain
fine0,70,1,33,33,2,0.29710340825,568,568,no_gain
fine0,77,1,33,33,2,0.324112809,568,568,no_gain
fine0,91,1,33,33,2,0.3781316105,568,568,no_gain
fine0,98,1,33,33,2,0.40514101125,568,568,no_gain
fine0,105,1,33,33,2,0.432150412,568,568,no_gain
fine0,112,1,33,33,2,0.45915981275,568,568,no_gain
fine0,119,1,33,33,2,0.48616921350000003,568,568,no_gain
fine0,126,1,33,33,2,0.51317861425,568,568,no_gain
fine0,133,1,33,33,2,0.540188015,568,568,no_gain
fine0,140,1,33,33,2,0.5671974157499999,568,568,no_gain
fine0,147,1,33,33,2,0.5942068165,568,568,no_gain
fine0,154,1,33,33,2,0.62121621725,568,568,no_gain
fine0,168,1,33,33,2,0.67523501875,568,568,no_gain
fine0,175,1,33,33,2,0.7022444195,568,568,no_gain
fine0,182,1,33,33,2,0.72925382025,568,568,no_gain
fine0,189,1,33,33,2,0.756263221,568,568,no_gain
fine0,196,1,33,33,2,0.78327262175,568,568,no_gain
fine0,203,1,33,33,2,0.8102820225,568,568,no_gain
fine0,210,1,33,33,2,0.8372914232499999,568,568,no_gain
fine0,217,1,33,33,2,0.864300824,568,568,no_gain
fine0,224,1,33,33,2,0.89131022475,568,568,no_gain
fine0,231,1,33,33,2,0.9183196255,568,568,no_gain
fine0,245,1,33,33,2,0.972338427,568,568,no_gain
fine0,252,1,33,33,2,0.99934782775,568,568,no_gain
fine0,259,1,33,33,2,1.0263572285,568,568,no_gain
fine0,266,1,33,33,2,1.05336662925,568,568,no_gain
depth-x,16455,early,47,42,2,0.8112786793542436,716,476,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 264, "before": 568, "block": [33, 34], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.013583832573782817, "k": 33, "miss": 0.0, "plane": -0.096255618, "residual": 0.0, "u": 33}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.013583843181659401, "k": 34, "miss": 0.0, "plane": -0.096255618, "residual": 0.0, "u": 34}], "decision": "keep", "n": 42, "ray": ["fine0", 70, "0"], "size": 44}
{"after": 233, "before": 264, "block": [34, 36], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583841171456501, "k": 34, "miss": 0.0, "plane": 0.3781316105, "residual": 0.0, "u": 45}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.013583848423927423, "k": 36, "miss": 0.0, "plane": 0.3781316105, "residual": 0.0, "u": 43}], "decision": "keep", "n": 44, "ray": ["fine0", 97, "0"], "size": 46}
{"after": 136, "before": 233, "block": [35, 38], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.01358381448046253, "k": 35, "miss": 0.0, "plane": 0.45915981275, "residual": 0.0, "u": 49}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.013583846492339392, "k": 38, "miss": 0.0, "plane": 0.096255618, "residual": 0.0, "u": 47}], "decision": "keep", "n": 46, "ray": ["fine0", 118, "0"], "size": 48}
{"after": 124, "before": 136, "block": [36], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583803410465833, "k": 36, "miss": 0.0, "plane": 0.51317861425, "residual": 0.0, "u": 53}], "decision": "keep", "n": 48, "ray": ["fine0", 132, "0"], "size": 49}
{"after": 111, "before": 124, "block": [37], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583811361162712, "k": 37, "miss": 0.0, "plane": 0.5671974157499999, "residual": 0.0, "u": 55}], "decision": "keep", "n": 49, "ray": ["fine0", 146, "0"], "size": 50}
{"after": 101, "before": 111, "block": [38], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583811780925492, "k": 38, "miss": 0.0, "plane": 0.62121621725, "residual": 0.0, "u": 57}], "decision": "keep", "n": 50, "ray": ["fine0", 160, "0"], "size": 51}
{"after": 87, "before": 101, "block": [39], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.01358382374267586, "k": 39, "miss": 0.0, "plane": 0.67523501875, "residual": 0.0, "u": 59}], "decision": "keep", "n": 51, "ray": ["fine0", 174, "0"], "size": 52}
{"after": 77, "before": 87, "block": [40], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583840290163685, "k": 40, "miss": 0.0, "plane": 0.72925382025, "residual": 0.0, "u": 61}], "decision": "keep", "n": 52, "ray": ["fine0", 188, "0"], "size": 53}
{"after": 62, "before": 77, "block": [41], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.01358382211228959, "k": 41, "miss": 0.0, "plane": 0.78327262175, "residual": 0.0, "u": 63}], "decision": "keep", "n": 53, "ray": ["fine0", 202, "0"], "size": 54}
{"after": 58, "before": 62, "block": [42], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583780594417783, "k": 42, "miss": 0.0, "plane": 0.8102820225, "residual": 0.0, "u": 65}], "decision": "keep", "n": 54, "ray": ["fine0", 209, "0"], "size": 55}
{"after": 53, "before": 58, "block": [43], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583787855037222, "k": 43, "miss": 0.0, "plane": 0.8372914232499999, "residual": 0.0, "u": 67}], "decision": "keep", "n": 55, "ray": ["fine0", 216, "0"], "size": 56}
{"after": 46, "before": 53, "block": [44], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.013583799892944448, "k": 44, "miss": 0.0, "plane": 0.864300824, "residual": 0.0, "u": 69}], "decision": "keep", "n": 56, "ray": ["fine0", 223, "0"], "size": 57}
{"after": 2, "before": 46, "block": [45], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.013583825039891861, "k": 45, "miss": 0.0, "plane": 0.096255618, "residual": 0.0, "u": 71}], "decision": "keep", "n": 57, "ray": ["fine0", 230, "0"], "size": 58}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -x early 112.75 cm² (16.911%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
