# ABO B07GPSQKV9: amazonbasics high-back, leather executive, swivel, adjustable office desk chair with casters, white

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 71 → 17. Baseline covered scan area 3.0702259 of 3.0708657 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,0,0,0,-0.10333730399999996,71,71,no_gain
coarse1,31,span,0,0,0,-0.05166865199999998,71,71,no_gain
coarse1,32,span,0,0,0,0.0,71,69,keep
coarse1,32,span,48,47,0,0.0,69,68,keep
coarse1,30,span,47,46,0,-0.10333730399999996,68,68,no_gain
coarse1,31,span,47,46,0,-0.05166865199999998,68,68,no_gain
coarse1,32,span,47,46,0,0.0,68,68,no_gain
coarse1,33,span,47,46,0,0.05166865199999998,68,68,no_gain
coarse1,34,span,47,46,0,0.10333730399999996,68,68,no_gain
fine1,134,1,47,46,0,-0.14762471999999996,68,67,keep
coarse1,30,span,48,53,0,-0.10333730399999996,67,67,no_gain
coarse1,31,span,48,53,0,-0.05166865199999998,67,67,no_gain
coarse1,32,span,48,53,0,0.0,67,67,no_gain
coarse1,33,span,48,53,0,0.05166865199999998,67,67,no_gain
coarse1,34,span,48,53,0,0.10333730399999996,67,67,no_gain
fine1,135,span,48,53,0,-0.07381235999999998,67,67,no_gain
fine1,137,span,48,53,0,0.07381235999999997,67,67,no_gain
fine1,141,1,48,53,0,-0.14762471999999996,67,,degenerate
coarse1,30,span,0,48,2,0.5934049652999999,67,65,keep
coarse1,33,span,2,49,2,0.5934049652999999,65,64,keep
fine0,12,span,10,7,1,0.13731240399999994,64,60,keep
fine0,84,0,22,18,1,-0.20596860599999997,60,58,keep
coarse1,34,span,54,51,2,0.5934049652999999,58,58,no_gain
fine1,137,1,54,51,2,0.5598160049999998,58,58,no_gain
fine1,144,span,54,51,2,0.5878068052499997,58,58,no_gain
fine1,151,span,54,51,2,0.6157976054999997,58,58,no_gain
fine1,148,0,1,55,0,-0.14762471999999996,58,57,keep
fine0,92,0,24,61,1,-0.13731240399999997,57,55,keep
fine1,7,span,15,10,0,-0.22143707999999993,55,52,keep
fine0,93,0,26,65,1,-0.06865620199999999,52,49,keep
fine1,157,span,8,4,0,0.0,49,49,no_gain
fine1,157,span,7,3,0,0.0,49,49,no_gain
fine1,151,span,4,57,0,0.07381235999999997,49,49,no_gain
fine1,11,0,14,9,0,0.07381235999999997,49,47,keep
fine0,18,1,6,2,1,0.06865620199999997,47,45,keep
fine0,17,0,12,58,1,0.0,45,43,keep
fine1,123,0,3,56,2,0.5038344044999998,43,41,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 17, "before": 41, "block": [60], "coverage": 0.9999999999586686, "cuts": [{"axis": 2, "direction": "short", "hit": false, "initial": 0.03588419959333522, "k": 60, "miss": 0.0, "plane": 0.5934049652999999, "residual": 0.0, "u": 53}], "decision": "keep", "n": 63, "ray": ["coarse1", 30, "span"], "size": 64}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
