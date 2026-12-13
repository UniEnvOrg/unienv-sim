# ABO B07QCQ1J95: amazon brand – rivet contemporary channel-back dining chair, felt gray, set of 2

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 14 → 26 (budget 64). Lost through-rays and signed premature hits: 322 → 6. Baseline covered scan area 1.2553227 of 1.2553227 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,0,0,0,-0.08310960419999999,322,39,keep
fine0,105,span,1,15,1,-0.14394454199999998,39,36,keep
fine0,105,span,0,14,2,0.3601275439999999,36,34,keep
fine0,107,span,3,17,1,-0.047981513999999996,34,32,keep
fine0,109,span,4,21,1,0.04798151399999998,32,33,no_gain
fine0,110,span,4,21,1,0.09596302799999996,32,32,no_gain
fine0,111,span,4,21,1,0.14394454199999998,32,31,keep
fine1,107,0,5,23,0,-0.05936400299999999,31,29,keep
fine1,108,span,2,16,0,0.0,29,26,keep
fine1,109,span,7,25,0,0.05936400299999998,26,25,keep
fine1,109,0,3,27,0,0.05936400299999998,25,23,keep
fine1,110,0,4,31,0,0.11872800599999996,23,22,keep
fine1,110,0,10,29,0,0.11872800599999996,22,20,keep
fine1,119,span,1,19,2,0.4051434869999999,20,24,no_gain
fine1,111,span,5,33,0,0.17809200899999997,20,20,no_gain
fine1,111,span,11,35,0,0.17809200899999997,20,20,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 6, "before": 20, "block": [0], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.08086509933469976, "k": 0, "miss": 0.0, "plane": -0.14394454199999998, "residual": 0.0, "u": 18}], "decision": "keep", "n": 25, "ray": ["fine0", 105, "0"], "size": 26}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
