# ABO B07HZ6LL1P: amazon brand – rivet goodwin modern ottoman, 30.3"w, light-gray fabric

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

17 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 6 → 17 (budget 64). Lost through-rays and signed premature hits: 42 → 15. Baseline covered scan area 3.0044717 of 3.0044717 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,91,span,1,1,1,-0.20777770499999998,42,39,keep
fine0,92,span,2,7,1,-0.13851847,39,36,keep
fine0,93,span,3,9,1,-0.069259235,36,33,keep
fine0,94,span,4,11,1,0.0,33,30,keep
fine0,95,span,5,13,1,0.06925923499999997,30,27,keep
fine0,96,span,6,15,1,0.13851846999999995,27,24,keep
fine0,97,span,7,17,1,0.20777770499999998,24,21,keep
fine1,91,span,1,6,0,-0.246330528,21,21,no_gain
fine1,92,span,1,6,0,-0.164220352,21,21,no_gain
fine1,93,span,1,6,0,-0.082110176,21,21,no_gain
fine1,94,span,1,6,0,0.0,21,21,no_gain
fine1,95,span,1,6,0,0.08211017599999998,21,21,no_gain
fine1,96,span,1,6,0,0.16422035199999996,21,21,no_gain
fine1,97,span,1,6,0,0.246330528,21,21,no_gain
fine1,91,span,8,19,0,-0.246330528,21,21,no_gain
fine1,92,span,8,19,0,-0.164220352,21,21,no_gain
fine1,93,span,8,19,0,-0.082110176,21,21,no_gain
fine1,94,span,8,19,0,0.0,21,21,no_gain
fine1,95,span,8,19,0,0.08211017599999998,21,21,no_gain
fine1,96,span,8,19,0,0.16422035199999996,21,21,no_gain
fine1,97,span,8,19,0,0.246330528,21,21,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 18, "before": 21, "block": [1, 8], "coverage": 0.9999999988679327, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.12405666137047915, "k": 1, "miss": 0.0, "plane": -0.246330528, "residual": 0.0, "u": 6}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.12359500544332036, "k": 8, "miss": 0.0, "plane": -0.246330528, "residual": 0.0, "u": 19}], "decision": "keep", "n": 13, "ray": ["fine1", 91, "span"], "size": 15}
{"after": 15, "before": 18, "block": [2, 10], "coverage": 0.9999999988679327, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.09048891715337348, "k": 2, "miss": 0.0, "plane": -0.164220352, "residual": 0.0, "u": 23}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.044534134387221425, "k": 10, "miss": 0.0, "plane": -0.164220352, "residual": 0.0, "u": 21}], "decision": "keep", "n": 15, "ray": ["fine1", 92, "span"], "size": 17}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Colour variant of objects/abo/b07hyybhfh@0.1.0 (sha256:975df32041b63c0d688992144a1afa1163e2bb8bc050912dce4852975836bb17). Same glTF indices, vertex attributes (including UVs and normals), node transforms and primitive mode; visual OBJ numeric records checked identical. Uses its verified placement, collision and physical recipe. Base-colour atlas and ordered listing annotations from B07HZ6LL1P. Per-package checks: ABO-horizontal-v2, ABO-depth6-v3 (analytic individual hull intersections), ABO-visual-sweep-v1 (12 mm radius sphere). Any earlier decomposition and depth logs refer to the representative recipe.
