# ABO B073G947XM: amazon brand – stone & beam union modern storage bench, emerald

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 6 → 12 (budget 64). Lost through-rays and signed premature hits: 58 → 2. Baseline covered scan area 3.8981444 of 3.8981444 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,3,span,0,0,1,-0.10599602999999999,58,37,keep
coarse0,9,span,1,7,1,0.10599602999999994,37,36,keep
coarse0,10,span,2,9,2,0.0650983762,36,32,keep
coarse1,1,span,0,6,0,-0.34617421649999996,32,32,no_gain
coarse1,2,span,0,6,0,-0.27693937319999995,32,32,no_gain
coarse1,3,span,0,6,0,-0.2077045299,32,32,no_gain
coarse1,4,span,0,6,0,-0.13846968659999997,32,32,no_gain
coarse1,5,span,0,6,0,-0.06923484329999996,32,32,no_gain
coarse1,6,span,0,6,0,0.0,32,32,no_gain
coarse1,7,span,0,6,0,0.06923484330000002,32,32,no_gain
coarse1,8,span,0,6,0,0.13846968660000003,32,32,no_gain
coarse1,9,span,0,6,0,0.2077045299,32,32,no_gain
coarse1,10,span,0,6,0,0.27693937320000006,32,32,no_gain
coarse1,11,span,0,6,0,0.3461742165,32,32,no_gain
fine1,28,span,0,6,0,-0.29672075699999995,32,32,no_gain
fine1,29,span,0,6,0,-0.197813838,32,32,no_gain
fine1,30,span,0,6,0,-0.098906919,32,32,no_gain
fine1,32,span,0,6,0,0.09890691899999997,32,32,no_gain
fine1,33,span,0,6,0,0.19781383799999994,32,32,no_gain
fine1,34,span,0,6,0,0.29672075699999995,32,32,no_gain
fine1,28,span,2,10,0,-0.29672075699999995,32,32,no_gain
fine1,29,span,2,10,0,-0.197813838,32,32,no_gain
fine1,30,span,2,10,0,-0.098906919,32,32,no_gain
fine1,31,span,2,10,0,0.0,32,32,no_gain
fine1,32,span,2,10,0,0.09890691899999997,32,32,no_gain
fine1,33,span,2,10,0,0.19781383799999994,32,32,no_gain
fine1,34,span,2,10,0,0.29672075699999995,32,32,no_gain
coarse1,1,span,3,11,0,-0.34617421649999996,32,32,no_gain
coarse1,2,span,3,11,0,-0.27693937319999995,32,32,no_gain
coarse1,3,span,3,11,0,-0.2077045299,32,32,no_gain
coarse1,4,span,3,11,0,-0.13846968659999997,32,32,no_gain
coarse1,5,span,3,11,0,-0.06923484329999996,32,32,no_gain
coarse1,6,span,3,11,0,0.0,32,32,no_gain
coarse1,7,span,3,11,0,0.06923484330000002,32,32,no_gain
coarse1,8,span,3,11,0,0.13846968660000003,32,32,no_gain
coarse1,9,span,3,11,0,0.2077045299,32,32,no_gain
coarse1,10,span,3,11,0,0.27693937320000006,32,32,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 2, "before": 32, "block": [0, 2, 3], "coverage": 1.0000000000000002, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.09363598280984754, "k": 0, "miss": 0.0, "plane": -0.34617421649999996, "residual": 0.0, "u": 6}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.08808614548023247, "k": 2, "miss": 0.0, "plane": -0.34617421649999996, "residual": 0.0, "u": 10}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.07427729415013301, "k": 3, "miss": 0.0, "plane": -0.34617421649999996, "residual": 0.0, "u": 11}], "decision": "keep", "n": 9, "ray": ["coarse1", 1, "span"], "size": 12}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
