# ABO B07N2Y6C96: amazonbasics modern faux leather pull-tab recliner chair - black

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 26 → 15. Baseline covered scan area 8.4527316 of 8.4527316 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,1,span,17,17,0,-0.16614061599999996,26,26,no_gain
fine1,2,span,17,17,0,-0.08307030799999998,26,26,no_gain
fine1,3,span,17,17,0,0.0,26,26,no_gain
fine1,4,span,17,17,0,0.08307030799999997,26,26,no_gain
fine1,5,span,17,17,0,0.16614061599999994,26,26,no_gain
fine1,6,span,17,17,0,0.24921092399999994,26,26,no_gain
fine1,1,span,18,18,0,-0.16614061599999996,26,26,no_gain
fine1,2,span,18,18,0,-0.08307030799999998,26,26,no_gain
fine1,3,span,18,18,0,0.0,26,26,no_gain
fine1,4,span,18,18,0,0.08307030799999997,26,26,no_gain
fine1,5,span,18,18,0,0.16614061599999994,26,26,no_gain
fine1,6,span,18,18,0,0.24921092399999994,26,26,no_gain
fine1,204,span,30,30,2,0.8112589724999999,26,18,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 15, "before": 18, "block": [17, 18], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.02316786999999998, "k": 17, "miss": 0.0, "plane": -0.16614061599999996, "residual": 0.0, "u": 17}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.02316786999999998, "k": 18, "miss": 0.0, "plane": -0.16614061599999996, "residual": 0.0, "u": 18}], "decision": "keep", "n": 49, "ray": ["fine1", 1, "span"], "size": 51}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
