# ABO B07QZ21D72: amazon brand movian scutari sofa bed

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

53 bounded convex pieces. Connected components subdivided by 40 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 53 (budget 64). Lost through-rays and signed premature hits: 24 → 9. Baseline covered scan area 6.9275894 of 6.9314242 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,28,span,11,11,1,-0.3659999249999999,24,24,no_gain
fine0,29,span,11,11,1,-0.24399994999999997,24,25,no_gain
fine0,30,span,11,11,1,-0.12199997499999998,24,25,no_gain
fine0,31,span,11,11,1,0.0,24,24,no_gain
fine0,32,span,11,11,1,0.12199997499999994,24,25,no_gain
fine0,33,span,11,11,1,0.24399994999999988,24,25,no_gain
fine0,34,span,11,11,1,0.3659999249999999,24,25,no_gain
fine1,81,1,11,11,0,0.09100004299999996,24,24,no_gain
fine1,82,1,11,11,0,0.18200008599999992,24,23,keep
fine0,28,1,12,49,1,-0.3659999249999999,23,23,no_gain
fine0,29,span,12,49,1,-0.24399994999999997,23,23,no_gain
fine0,30,span,12,49,1,-0.12199997499999998,23,24,no_gain
fine0,31,span,12,49,1,0.0,23,23,no_gain
fine0,32,span,12,49,1,0.12199997499999994,23,23,no_gain
fine0,33,span,12,49,1,0.24399994999999988,23,23,no_gain
fine0,34,span,12,49,1,0.3659999249999999,23,23,no_gain
fine1,82,1,12,49,2,0.2729999759999999,23,21,keep
fine0,28,span,12,50,1,-0.3659999249999999,21,22,no_gain
fine0,29,span,12,50,1,-0.24399994999999997,21,22,no_gain
fine0,30,span,12,50,1,-0.12199997499999998,21,22,no_gain
fine0,31,span,12,50,1,0.0,21,22,no_gain
fine0,32,span,12,50,1,0.12199997499999994,21,21,no_gain
fine0,33,span,12,50,1,0.24399994999999988,21,22,no_gain
fine0,34,span,12,50,1,0.3659999249999999,21,21,no_gain
fine0,28,span,10,10,1,-0.3659999249999999,21,21,no_gain
fine0,29,span,10,10,1,-0.24399994999999997,21,21,no_gain
fine0,30,span,10,10,1,-0.12199997499999998,21,21,no_gain
fine0,31,span,10,10,1,0.0,21,21,no_gain
fine0,32,span,10,10,1,0.12199997499999994,21,21,no_gain
fine0,33,span,10,10,1,0.24399994999999988,21,21,no_gain
fine0,34,span,10,10,1,0.3659999249999999,21,21,no_gain
fine0,28,span,11,48,1,-0.3659999249999999,21,21,no_gain
fine0,29,span,11,48,1,-0.24399994999999997,21,21,no_gain
fine0,30,span,11,48,1,-0.12199997499999998,21,22,no_gain
fine0,31,span,11,48,1,0.0,21,21,no_gain
fine0,32,span,11,48,1,0.12199997499999994,21,23,no_gain
fine0,33,span,11,48,1,0.24399994999999988,21,23,no_gain
fine0,34,span,11,48,1,0.3659999249999999,21,23,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 9, "before": 21, "block": [10, 11, 12], "coverage": 0.9999999999999999, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.048053823353787106, "k": 10, "miss": 0.0, "plane": -0.3659999249999999, "residual": 0.0, "u": 10}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.2725964369999999, "k": 11, "miss": 0.0, "plane": -0.3659999249999999, "residual": 0.0, "u": 48}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.03204153097845419, "k": 12, "miss": 0.0, "plane": -0.3659999249999999, "residual": 0.0, "u": 50}], "decision": "keep", "n": 50, "ray": ["fine0", 28, "span"], "size": 53}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07r3t74j7`. The render and geometry use this listing’s own scan.
