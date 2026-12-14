# ABO B07HSDY12Q: white dining chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 110 → 6. Baseline covered scan area 1.5467022 of 1.5467022 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,238,span,3,3,1,-0.15998600699999996,110,73,keep
fine0,249,0,4,49,1,0.053328668999999974,73,47,keep
fine0,206,0,12,10,2,0.5516962424999998,47,47,no_gain
fine0,213,0,12,10,2,0.5700861172499998,47,47,no_gain
fine0,220,0,12,10,2,0.5884759919999998,47,47,no_gain
fine0,227,0,12,10,2,0.6068658667499999,47,47,no_gain
fine0,234,0,12,10,2,0.6252557414999999,47,47,no_gain
fine0,241,0,12,10,2,0.6436456162499998,47,47,no_gain
fine0,248,0,12,10,2,0.6620354909999998,47,47,no_gain
fine0,255,0,12,10,2,0.6804253657499998,47,47,no_gain
fine0,262,0,12,10,2,0.6988152404999998,47,47,no_gain
fine0,258,span,5,51,1,0.15998600699999996,47,42,keep
fine0,260,span,4,50,1,-0.10665733799999998,42,37,keep
fine0,173,span,2,2,1,0.10665733799999995,37,34,keep
fine0,168,1,1,1,1,-0.15998600699999996,34,31,keep
fine0,264,0,8,52,1,0.10665733799999995,31,29,keep
fine1,164,0,36,29,0,0.0,29,28,keep
fine1,162,0,38,30,0,-0.09994368799999997,28,28,no_gain
fine1,166,0,43,35,0,0.09994368799999995,28,28,no_gain
fine1,140,0,33,26,2,0.38618736974999984,28,27,keep
fine1,140,0,35,27,2,0.38618736974999984,27,25,keep
fine1,164,1,42,32,0,0.0,25,25,no_gain
fine1,163,1,51,41,0,-0.04997184399999999,25,25,no_gain
fine0,174,1,4,57,1,0.15998600699999996,25,24,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 6, "before": 24, "block": [18], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.006016478619110879, "k": 18, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 10}], "decision": "keep", "n": 59, "ray": ["fine0", 206, "0"], "size": 60}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
