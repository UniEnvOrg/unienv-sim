# ABO B083VMSRRJ: black armless sofa with a broad flat seat

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 7 → 12 (budget 64). Lost through-rays and signed premature hits: 30 → 1. Baseline covered scan area 7.3055037 of 7.3074965 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,158,1,4,4,1,0.12248995299999996,30,30,no_gain
fine0,177,1,5,5,1,-0.12248995299999998,30,30,no_gain
fine1,145,0,1,1,0,0.15239999199999993,30,29,keep
fine1,146,0,2,8,0,0.22859998799999992,29,29,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 22, "before": 29, "block": [5], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": false, "initial": 0.011304541275169666, "k": 5, "miss": 0.0, "plane": 0.38524997699999985, "residual": 0.0, "u": 4}], "decision": "keep", "n": 8, "ray": ["fine0", 158, "1"], "size": 9}
{"after": 18, "before": 22, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": false, "initial": 0.0463601377887945, "k": 7, "miss": 0.0, "plane": 0.4354999739999999, "residual": 0.0, "u": 5}], "decision": "keep", "n": 9, "ray": ["fine0", 177, "1"], "size": 10}
{"after": 8, "before": 18, "block": [6], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.0015380360402260096, "k": 6, "miss": 0.0, "plane": 0.12248995299999996, "residual": 0.0, "u": 10}], "decision": "keep", "n": 10, "ray": ["fine0", 207, "1"], "size": 11}
{"after": 1, "before": 8, "block": [9], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.024706038062206448, "k": 9, "miss": 0.0, "plane": -0.12248995299999998, "residual": 0.0, "u": 12}], "decision": "keep", "n": 11, "ray": ["fine0", 205, "1"], "size": 12}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Listing size disregarded: both scan and listing fit the category prior; native scan kept.

Proxy geometry is approximate; local detail and openings may differ.
