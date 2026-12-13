# ABO B081H44MHD: amazonbasics classic puresoft pu-padded mid-back office computer desk chair with armrest - cream

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 68 → 15. Baseline covered scan area 2.4924657 of 2.5059196 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,45,45,0,-0.09361847739999998,68,68,no_gain
coarse1,31,span,45,45,0,-0.046809238700000005,68,68,no_gain
fine1,141,1,45,45,0,-0.13374068199999997,68,67,keep
coarse1,30,span,44,44,0,-0.09361847739999998,67,67,no_gain
coarse1,31,span,44,44,0,-0.046809238700000005,67,67,no_gain
fine1,141,0,44,44,0,-0.13374068199999997,67,67,no_gain
fine1,142,span,44,44,0,-0.06687034099999999,67,67,no_gain
fine1,150,span,44,44,0,0.0,67,67,no_gain
fine1,151,span,44,44,0,0.06687034099999997,67,67,no_gain
fine1,159,span,44,44,0,0.13374068199999994,67,67,no_gain
coarse1,30,span,46,49,0,-0.09361847739999998,67,67,no_gain
coarse1,31,span,46,49,0,-0.046809238700000005,67,67,no_gain
fine1,141,1,46,49,0,-0.13374068199999997,67,,degenerate
fine1,142,span,46,49,0,-0.06687034099999999,67,67,no_gain
fine1,150,span,46,49,0,0.0,67,67,no_gain
fine1,151,span,46,49,0,0.06687034099999997,67,67,no_gain
fine1,159,span,46,49,0,0.13374068199999994,67,67,no_gain
fine0,15,span,18,18,1,-0.13255428,67,64,keep
fine0,19,span,20,19,1,0.13255427999999994,64,58,keep
fine0,17,1,22,20,2,0.07985723924999999,58,54,keep
fine1,86,span,10,10,0,-0.06687034099999999,54,51,keep
fine0,20,span,17,16,1,0.19883141999999995,51,48,keep
fine0,14,span,19,17,1,-0.19883141999999995,48,45,keep
fine0,98,0,44,38,1,-0.19883141999999995,45,43,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 38, "before": 43, "block": [51, 53], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.022221595451981574, "k": 51, "miss": 0.0, "plane": -0.09361847739999998, "residual": 0.017149159, "u": 44}, {"axis": 2, "direction": "short", "hit": false, "initial": 0.021750697069251035, "k": 53, "miss": 0.0, "plane": 0.5643244906999999, "residual": 0.0, "u": 49}], "decision": "keep", "n": 56, "ray": ["coarse1", 30, "span"], "size": 58}
{"after": 34, "before": 38, "block": [52], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.01815607380837575, "k": 52, "miss": 0.0, "plane": -0.046809238700000005, "residual": 0.0, "u": 67}], "decision": "keep", "n": 58, "ray": ["coarse1", 31, "span"], "size": 59}
{"after": 15, "before": 34, "block": [56], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.02055690912335917, "k": 56, "miss": 0.0, "plane": 0.06687034099999997, "residual": 0.0, "u": 65}], "decision": "keep", "n": 59, "ray": ["fine1", 151, "span"], "size": 60}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
