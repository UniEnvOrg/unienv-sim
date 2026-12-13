# ABO B07HSBRV6W: amazon brand – stone & beam levy dining room kitchen chair, height, ivory

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 15 → 19 (budget 64). Lost through-rays and signed premature hits: 117 → 12. Baseline covered scan area 2.9198349 of 2.9198349 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,35,span,2,2,2,0.5413158921999999,117,117,no_gain
coarse1,43,span,2,2,2,0.7353725327999998,117,117,no_gain
fine1,145,span,2,2,2,0.5362091384999997,117,117,no_gain
fine1,151,span,2,2,2,0.5617429069999997,117,117,no_gain
fine1,158,span,2,2,2,0.5872766754999997,117,117,no_gain
fine1,164,span,2,2,2,0.6128104439999998,117,117,no_gain
fine1,171,span,2,2,2,0.6383442124999998,117,117,no_gain
fine1,177,span,2,2,2,0.6638779809999998,117,117,no_gain
fine1,184,span,2,2,2,0.6894117494999997,117,117,no_gain
fine1,191,span,2,2,2,0.7149455179999997,117,117,no_gain
fine1,198,span,2,2,2,0.7404792864999997,117,117,no_gain
fine1,204,span,2,2,2,0.7660130549999997,117,117,no_gain
fine1,211,span,2,2,2,0.7915468234999997,117,117,no_gain
fine1,218,span,2,2,2,0.8170805919999997,117,117,no_gain
fine1,225,span,2,2,2,0.8426143604999997,117,117,no_gain
fine1,232,span,2,2,2,0.8681481289999997,117,117,no_gain
fine1,238,span,2,2,2,0.8936818974999997,117,117,no_gain
fine1,245,span,2,2,2,0.9192156659999996,117,117,no_gain
fine1,252,span,2,2,2,0.9447494344999997,117,117,no_gain
coarse1,35,span,3,3,2,0.5413158921999999,117,117,no_gain
coarse1,43,span,3,3,2,0.7353725327999998,117,117,no_gain
fine1,145,span,3,3,2,0.5362091384999997,117,117,no_gain
fine1,151,span,3,3,2,0.5617429069999997,117,117,no_gain
fine1,158,span,3,3,2,0.5872766754999997,117,117,no_gain
fine1,164,span,3,3,2,0.6128104439999998,117,117,no_gain
fine1,171,span,3,3,2,0.6383442124999998,117,117,no_gain
fine1,177,span,3,3,2,0.6638779809999998,117,117,no_gain
fine1,184,span,3,3,2,0.6894117494999997,117,117,no_gain
fine1,191,span,3,3,2,0.7149455179999997,117,117,no_gain
fine1,198,span,3,3,2,0.7404792864999997,117,117,no_gain
fine1,204,span,3,3,2,0.7660130549999997,117,117,no_gain
fine1,211,span,3,3,2,0.7915468234999997,117,117,no_gain
fine1,218,span,3,3,2,0.8170805919999997,117,117,no_gain
fine1,225,span,3,3,2,0.8426143604999997,117,117,no_gain
fine1,232,span,3,3,2,0.8681481289999997,117,117,no_gain
fine1,238,span,3,3,2,0.8936818974999997,117,117,no_gain
fine1,245,span,3,3,2,0.9192156659999996,117,117,no_gain
fine1,252,span,3,3,2,0.9447494344999997,117,117,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 50, "before": 117, "block": [2, 3], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.04596430970865277, "k": 2, "miss": 0.0, "plane": 0.5413158921999999, "residual": 0.0, "u": 2}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.04626129360251574, "k": 3, "miss": 0.0, "plane": 0.5413158921999999, "residual": 0.0, "u": 3}], "decision": "keep", "n": 15, "ray": ["coarse1", 35, "span"], "size": 17}
{"after": 12, "before": 50, "block": [3, 5], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.04369681010723407, "k": 3, "miss": 0.0, "plane": 0.7353725327999998, "residual": 0.0, "u": 18}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.04395666167853973, "k": 5, "miss": 0.0, "plane": 0.7353725327999998, "residual": 0.0, "u": 16}], "decision": "keep", "n": 17, "ray": ["coarse1", 43, "span"], "size": 19}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
