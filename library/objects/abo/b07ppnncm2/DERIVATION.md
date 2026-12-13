# ABO B07PPNNCM2: amazonbasics modern 5-tier ladder bookshelf organizer with solid rubber wood frame, white

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

40 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 32 → 40 (budget 64). Lost through-rays and signed premature hits: 89 → 15. Baseline covered scan area 2.8831556 of 2.8890554 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,33,span,4,4,2,0.9431113726,89,89,no_gain
coarse0,48,span,4,4,2,1.2812079023999998,89,89,no_gain
fine0,137,span,4,4,2,0.88972771,89,89,no_gain
fine0,144,span,4,4,2,0.9342140954999998,89,89,no_gain
fine0,151,span,4,4,2,0.9787004809999998,89,89,no_gain
fine0,158,span,4,4,2,1.0231868665,89,89,no_gain
fine0,166,span,4,4,2,1.0676732519999999,89,89,no_gain
fine0,173,span,4,4,2,1.1121596375,89,89,no_gain
fine0,180,span,4,4,2,1.156646023,89,89,no_gain
fine0,187,span,4,4,2,1.2011324085,89,89,no_gain
fine0,194,span,4,4,2,1.2456187939999999,89,89,no_gain
fine0,202,span,4,4,2,1.2901051794999998,89,89,no_gain
fine0,209,span,4,4,2,1.334591565,89,89,no_gain
fine0,216,span,4,4,2,1.3790779504999997,89,89,no_gain
fine0,223,span,4,4,2,1.4235643359999999,89,89,no_gain
fine0,230,span,4,4,2,1.4680507214999998,89,89,no_gain
coarse0,33,span,3,3,2,0.9431113726,89,89,no_gain
coarse0,48,span,3,3,2,1.2812079023999998,89,89,no_gain
fine0,137,span,3,3,2,0.88972771,89,89,no_gain
fine0,144,span,3,3,2,0.9342140954999998,89,89,no_gain
fine0,151,span,3,3,2,0.9787004809999998,89,89,no_gain
fine0,158,span,3,3,2,1.0231868665,89,89,no_gain
fine0,166,span,3,3,2,1.0676732519999999,89,89,no_gain
fine0,173,span,3,3,2,1.1121596375,89,89,no_gain
fine0,180,span,3,3,2,1.156646023,89,89,no_gain
fine0,187,span,3,3,2,1.2011324085,89,89,no_gain
fine0,194,span,3,3,2,1.2456187939999999,89,89,no_gain
fine0,202,span,3,3,2,1.2901051794999998,89,89,no_gain
fine0,209,span,3,3,2,1.334591565,89,89,no_gain
fine0,216,span,3,3,2,1.3790779504999997,89,89,no_gain
fine0,223,span,3,3,2,1.4235643359999999,89,89,no_gain
fine0,230,span,3,3,2,1.4680507214999998,89,89,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 78, "before": 89, "block": [3, 4], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02094229999999997, "k": 3, "miss": 0.0, "plane": 0.023893795800000006, "residual": 0.0, "u": 3}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020942300000000025, "k": 4, "miss": 0.0, "plane": 0.023893795800000006, "residual": 0.0, "u": 4}], "decision": "keep", "n": 32, "ray": ["coarse0", 33, "span"], "size": 34}
{"after": 63, "before": 78, "block": [4, 6], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.02094229999999997, "k": 4, "miss": 0.0, "plane": 0.9431113726, "residual": 0.0, "u": 35}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.020942300000000025, "k": 6, "miss": 0.0, "plane": 0.9431113726, "residual": 0.0, "u": 33}], "decision": "keep", "n": 34, "ray": ["coarse0", 35, "span"], "size": 36}
{"after": 29, "before": 63, "block": [5, 8], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02094229999999997, "k": 5, "miss": 0.0, "plane": 0.07168138740000002, "residual": 0.0, "u": 39}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020942300000000025, "k": 8, "miss": 0.0, "plane": 0.07168138740000002, "residual": 0.0, "u": 37}], "decision": "keep", "n": 36, "ray": ["coarse0", 48, "span"], "size": 38}
{"after": 15, "before": 29, "block": [6, 10], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.02094229999999997, "k": 6, "miss": 0.0, "plane": 1.2812079023999998, "residual": 0.0, "u": 43}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.020942300000000025, "k": 10, "miss": 0.0, "plane": 1.2812079023999998, "residual": 0.0, "u": 41}], "decision": "keep", "n": 38, "ray": ["coarse0", 49, "span"], "size": 40}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
