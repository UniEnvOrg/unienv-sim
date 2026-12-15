# ABO B07QCMBCX7: amazon brand – rivet blanchard living room chair with swivel base, stucco

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 29 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 35 → 64 (budget 64). Lost through-rays and signed premature hits: 217 → 3. Baseline covered scan area 2.5723380 of 2.5725271 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,39,span,7,7,2,0.7314979679999998,217,89,keep
coarse1,36,span,7,35,0,0.24891999999999997,89,82,keep
fine0,140,1,7,37,1,-0.21335999999999994,82,83,no_gain
fine0,141,1,7,37,1,-0.14223999999999998,82,88,no_gain
fine0,142,1,7,37,1,-0.07111999999999999,82,89,no_gain
fine0,143,1,7,37,1,0.0,82,91,no_gain
fine0,144,1,7,37,1,0.07111999999999996,82,91,no_gain
fine0,145,1,7,37,1,0.14223999999999992,82,89,no_gain
fine0,146,1,7,37,1,0.21335999999999994,82,82,no_gain
fine1,169,0,7,37,0,-0.17779999999999996,82,71,keep
fine0,140,1,8,40,1,-0.21335999999999994,71,64,keep
fine0,140,1,9,42,1,-0.21335999999999994,64,,degenerate
fine0,141,1,9,42,1,-0.14223999999999998,64,63,keep
fine0,142,1,10,44,2,0.5333839349999997,63,59,keep
fine0,150,1,11,46,1,0.0,59,53,keep
fine0,151,1,12,48,1,0.07111999999999996,53,44,keep
fine0,152,1,13,50,1,0.14223999999999992,44,36,keep
fine0,133,1,15,38,1,-0.21335999999999994,36,36,no_gain
fine0,134,1,15,38,1,-0.14223999999999998,36,36,no_gain
fine0,135,1,15,38,1,-0.07111999999999999,36,36,no_gain
fine0,136,1,15,38,1,0.0,36,36,no_gain
fine0,137,1,15,38,1,0.07111999999999996,36,36,no_gain
fine0,138,1,15,38,1,0.14223999999999992,36,36,no_gain
fine0,139,1,15,38,1,0.21335999999999994,36,36,no_gain
fine1,132,0,15,38,2,0.4825854649999998,36,36,no_gain
fine1,139,span,15,38,2,0.5079846999999998,36,33,keep
fine0,153,1,14,52,1,0.21335999999999994,33,24,keep
fine0,133,1,17,54,1,-0.21335999999999994,24,24,no_gain
fine0,134,1,17,54,1,-0.14223999999999998,24,24,no_gain
fine0,135,1,17,54,1,-0.07111999999999999,24,24,no_gain
fine0,136,1,17,54,1,0.0,24,24,no_gain
fine0,137,1,17,54,1,0.07111999999999996,24,24,no_gain
fine0,138,1,17,54,1,0.14223999999999992,24,24,no_gain
fine0,139,1,17,54,1,0.21335999999999994,24,24,no_gain
fine0,141,1,7,39,1,-0.14223999999999998,24,25,no_gain
fine0,143,1,7,39,1,0.0,24,25,no_gain
fine0,146,1,7,39,1,0.21335999999999994,24,24,no_gain
fine1,18,span,0,0,0,0.08889999999999997,24,21,keep
fine0,140,1,10,43,2,0.5333839349999997,21,15,keep
fine0,140,1,11,60,2,0.5333839349999997,15,,degenerate
fine0,147,1,11,60,2,0.5587831699999998,15,15,no_gain
fine0,154,1,11,60,2,0.5841824049999997,15,16,no_gain
fine0,144,1,15,51,2,0.5333839349999997,15,,degenerate
fine1,132,0,18,53,2,0.4825854649999998,15,16,no_gain
depth+z,26842,early,14,66,1,0.12585842696629207,9226,8086,keep
depth+z,20824,early,13,65,1,0.017979775280898835,6409,6244,keep
depth+z,20843,early,14,72,0,-0.027905829596412524,6244,5386,keep
depth+z,11920,early,13,71,0,-0.039865470852017915,5270,4289,keep
depth+z,5473,early,9,41,0,0.03986547085201797,4289,4098,keep
depth+z,29766,early,19,70,0,-0.015946188340807133,4102,3957,keep
depth+z,8129,early,11,67,0,-0.039865470852017915,3956,3458,keep
depth+z,26175,early,17,73,1,0.11387191011235948,3458,3319,keep
depth+z,5892,early,9,77,0,-0.0677713004484305,3319,3202,keep
depth+z,4830,early,11,78,0,0.14351569506726458,3204,3185,keep
depth+z,31770,early,21,74,1,0.21375955056179774,3196,2851,keep
depth+z,32654,early,30,56,0,-0.059798206278026844,2851,2793,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 14, "before": 15, "block": [10, 12, 18, 19], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.2836427312281194, "k": 10, "miss": 0.0, "plane": 0.5079846999999998, "residual": 0.0, "u": 59}, {"axis": 2, "direction": "short", "hit": true, "initial": 0.2836427312281204, "k": 12, "miss": 0.0, "plane": 0.5079846999999998, "residual": 0.0, "u": 45}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.005079893595616225, "k": 18, "miss": 0.0, "plane": -0.14223999999999998, "residual": 0.0, "u": 53}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.0070251589692365, "k": 19, "miss": 0.0, "plane": -0.14223999999999998, "residual": 0.0, "u": 54}], "decision": "keep", "n": 48, "ray": ["fine0", 134, "1"], "size": 52}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 1148.43 cm² (20.693%), +x early 319.95 cm² (6.555%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qjxk4cd`. The render and geometry use this listing’s own scan.
