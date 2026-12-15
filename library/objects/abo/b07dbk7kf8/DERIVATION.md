# ABO B07DBK7KF8: amazon brand – ravenna home wood and metal detailed swivel kitchen bar stool, height, dark espresso

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 113 → 69. Baseline covered scan area 1.0998919 of 1.1033680 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,201,0,18,18,2,0.82202040625,113,113,no_gain
fine1,208,0,18,18,2,0.8503659375,113,113,no_gain
fine1,215,0,18,18,2,0.87871146875,113,113,no_gain
fine1,221,1,18,18,2,0.9070569999999999,113,113,no_gain
fine1,229,0,18,18,2,0.93540253125,113,113,no_gain
fine1,236,0,18,18,2,0.9637480625,113,113,no_gain
fine1,243,0,18,18,2,0.99209359375,113,113,no_gain
fine1,250,0,18,18,2,1.020439125,113,113,no_gain
fine0,181,span,0,0,2,0.7369838125,113,108,keep
fine1,199,0,21,20,2,0.82202040625,108,108,no_gain
fine1,206,0,21,20,2,0.8503659375,108,108,no_gain
fine1,213,0,21,20,2,0.87871146875,108,108,no_gain
fine1,219,0,21,20,2,0.9070569999999999,108,108,no_gain
fine1,227,0,21,20,2,0.93540253125,108,108,no_gain
fine1,234,0,21,20,2,0.9637480625,108,108,no_gain
fine1,241,0,21,20,2,0.99209359375,108,108,no_gain
fine1,248,0,21,20,2,1.020439125,108,108,no_gain
fine1,211,0,20,19,2,0.87871146875,108,108,no_gain
fine1,218,0,20,19,2,0.9070569999999999,108,108,no_gain
fine1,225,0,20,19,2,0.93540253125,108,108,no_gain
fine1,231,0,20,19,2,0.9637480625,108,108,no_gain
fine1,239,0,20,19,2,0.99209359375,108,108,no_gain
fine1,246,0,20,19,2,1.020439125,108,108,no_gain
fine1,189,0,1,49,2,0.793674875,108,104,keep
fine1,197,0,21,19,2,0.82202040625,104,104,no_gain
fine1,204,0,21,19,2,0.8503659375,104,104,no_gain
fine0,147,0,11,9,2,0.6236016874999999,104,101,keep
fine1,133,0,9,7,2,0.566910625,101,98,keep
fine0,147,0,11,8,2,0.6236016874999999,98,94,keep
fine1,139,0,47,42,2,0.566910625,94,91,keep
fine1,140,0,10,55,2,0.59525615625,91,89,keep
fine1,146,0,49,59,2,0.59525615625,89,87,keep
coarse0,10,span,3,1,2,0.1473967625,87,83,keep
coarse0,10,span,7,4,2,0.1473967625,83,75,keep
fine1,147,span,13,61,0,-0.129596616,75,72,keep
fine1,153,span,53,63,0,0.129596616,72,69,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 69, "before": 69, "block": [27], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.004652315110819427, "k": 27, "miss": 0.0, "plane": 0.08639774399999998, "residual": 0.003322798, "u": 18}], "decision": "no_gain", "n": 60, "ray": ["fine1", 201, "0"], "size": 61}
{"after": 69, "before": 69, "block": [27], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.005020876422111131, "k": 27, "miss": 0.0, "plane": 0.129596616, "residual": 0.003156615, "u": 18}], "decision": "no_gain", "n": 60, "ray": ["fine1", 216, "0"], "size": 61}
{"after": 69, "before": 69, "block": [27, 29], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.004900853527579296, "k": 27, "miss": 0.0, "plane": 0.04319887199999999, "residual": 0.003173638, "u": 18}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.00430225360865677, "k": 29, "miss": 0.0, "plane": 0.9070569999999999, "residual": 0.0024141, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 221, "0"], "size": 62}
{"after": 69, "before": 69, "block": [27], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006590967745325305, "k": 27, "miss": 0.0, "plane": 0.99209359375, "residual": 0.003929498, "u": 18}], "decision": "no_gain", "n": 60, "ray": ["fine1", 243, "0"], "size": 61}
{"after": 69, "before": 69, "block": [27], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.004652505892356107, "k": 27, "miss": 0.0, "plane": 1.020439125, "residual": 0.003433062, "u": 18}], "decision": "no_gain", "n": 60, "ray": ["fine1", 250, "0"], "size": 61}
{"after": 69, "before": 69, "block": [28], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.004615886453997575, "k": 28, "miss": 0.0, "plane": -0.086397744, "residual": 0.00331255, "u": 19}], "decision": "no_gain", "n": 60, "ray": ["fine1", 197, "0"], "size": 61}
{"after": 69, "before": 69, "block": [28], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.0050024378036021, "k": 28, "miss": 0.0, "plane": -0.129596616, "residual": 0.00314628, "u": 19}], "decision": "no_gain", "n": 60, "ray": ["fine1", 210, "0"], "size": 61}
{"after": 69, "before": 69, "block": [28, 29], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.004910534487406193, "k": 28, "miss": 0.0, "plane": -0.043198872, "residual": 0.003390688, "u": 19}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.004302416246304563, "k": 29, "miss": 0.0, "plane": 0.9070569999999999, "residual": 0.0024141, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 219, "0"], "size": 62}
{"after": 69, "before": 69, "block": [28], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006587712996947714, "k": 28, "miss": 0.0, "plane": 0.99209359375, "residual": 0.003729131, "u": 19}], "decision": "no_gain", "n": 60, "ray": ["fine1", 239, "0"], "size": 61}
{"after": 69, "before": 69, "block": [28], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.004652170316354676, "k": 28, "miss": 0.0, "plane": 1.020439125, "residual": 0.00306383, "u": 19}], "decision": "no_gain", "n": 60, "ray": ["fine1", 246, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.004164421531269669, "k": 29, "miss": 0.0, "plane": 0.82202040625, "residual": 0.00262406, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 199, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.005228690730567975, "k": 29, "miss": 0.0, "plane": 0.8503659375, "residual": 0.002554073, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 206, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.0062929599298664485, "k": 29, "miss": 0.0, "plane": 0.87871146875, "residual": 0.002484087, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 213, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.007357229129164755, "k": 29, "miss": 0.0, "plane": 0.20273798754273203, "residual": 0.002352828, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 220, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.007435654888653831, "k": 29, "miss": 0.0, "plane": 0.93540253125, "residual": 0.002458195, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 227, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006362323998702291, "k": 29, "miss": 0.0, "plane": 0.9637480625, "residual": 0.002536527, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 234, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.00528899310875075, "k": 29, "miss": 0.0, "plane": 0.99209359375, "residual": 0.00261486, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 241, "0"], "size": 61}
{"after": 69, "before": 69, "block": [29], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.004215662218799321, "k": 29, "miss": 0.0, "plane": 0.22899759431577132, "residual": 0.002692293, "u": 20}], "decision": "no_gain", "n": 60, "ray": ["fine1", 248, "0"], "size": 61}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07dbcfm4r`. The render and geometry use this listing’s own scan.
