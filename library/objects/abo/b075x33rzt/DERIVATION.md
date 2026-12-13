# ABO B075X33RZT: amazon brand – stone & beam st. cloud modern armless accent chair, carbon

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

29 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 21 → 29 (budget 64). Lost through-rays and signed premature hits: 138 → 21. Baseline covered scan area 5.3677528 of 5.3677528 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,15,span,3,3,0,-0.2643000247999999,138,136,keep
coarse1,15,span,2,2,0,-0.2643000247999999,136,88,keep
coarse1,35,span,3,24,0,0.19822501859999997,88,88,no_gain
coarse1,36,span,3,24,0,0.26430002480000003,88,88,no_gain
coarse1,37,span,3,24,0,0.330375031,88,88,no_gain
coarse1,43,span,3,24,0,-0.13215001239999996,88,88,no_gain
coarse1,44,span,3,24,0,-0.06607500619999995,88,88,no_gain
fine1,146,span,3,24,0,0.28317859799999995,88,88,no_gain
fine1,151,span,3,24,0,0.09439286599999996,88,88,no_gain
fine1,152,span,3,24,0,0.18878573199999993,88,88,no_gain
fine1,157,span,3,24,0,0.0,88,88,no_gain
fine1,163,span,3,24,0,-0.09439286599999999,88,88,no_gain
fine1,197,span,3,24,0,-0.18878573199999998,88,88,no_gain
coarse1,35,span,5,22,0,0.19822501859999997,88,88,no_gain
coarse1,36,span,5,22,0,0.26430002480000003,88,88,no_gain
coarse1,37,span,5,22,0,0.330375031,88,88,no_gain
coarse1,43,span,5,22,0,-0.13215001239999996,88,88,no_gain
coarse1,44,span,5,22,0,-0.06607500619999995,88,88,no_gain
fine1,146,span,5,22,0,0.28317859799999995,88,88,no_gain
fine1,151,span,5,22,0,0.09439286599999996,88,88,no_gain
fine1,152,span,5,22,0,0.18878573199999993,88,88,no_gain
fine1,157,span,5,22,0,0.0,88,88,no_gain
fine1,163,span,5,22,0,-0.09439286599999999,88,88,no_gain
fine1,197,span,5,22,0,-0.18878573199999998,88,88,no_gain
fine1,126,1,2,23,2,0.4806737087499999,88,87,keep
fine1,126,0,5,21,2,0.4806737087499999,87,86,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 46, "before": 86, "block": [4, 7], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.10392282221209614, "k": 4, "miss": 0.0, "plane": 0.19822501859999997, "residual": 0.0, "u": 24}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.1034597396146689, "k": 7, "miss": 0.0, "plane": 0.19822501859999997, "residual": 0.0, "u": 22}], "decision": "keep", "n": 25, "ray": ["coarse1", 35, "span"], "size": 27}
{"after": 21, "before": 46, "block": [4, 8], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.10117424869279101, "k": 4, "miss": 0.0, "plane": 0.7286001479999998, "residual": 0.0, "u": 31}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.10117259415726522, "k": 8, "miss": 0.0, "plane": 0.7286001479999998, "residual": 0.0, "u": 29}], "decision": "keep", "n": 27, "ray": ["coarse1", 43, "span"], "size": 29}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
