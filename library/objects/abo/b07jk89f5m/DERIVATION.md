# ABO B07JK89F5M: marca amazon - movian elbe - taburete, gris oscuro

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

22 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 17 → 22 (budget 64). Lost through-rays and signed premature hits: 72 → 48. Baseline covered scan area 0.2739404 of 0.2739404 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,192,0,3,3,2,0.30794959299999997,72,68,keep
fine0,132,0,2,2,2,0.20896579524999997,68,66,keep
fine0,147,0,1,1,2,0.24196039449999995,66,66,no_gain
fine0,154,0,1,1,2,0.25295859425,66,66,no_gain
fine0,161,0,1,1,2,0.263956794,66,66,no_gain
fine0,168,0,1,1,2,0.27495499375,66,66,no_gain
fine0,175,0,1,1,2,0.2859531935,66,66,no_gain
fine0,182,0,1,1,2,0.29695139325,66,66,no_gain
fine0,189,0,1,1,2,0.30794959299999997,66,66,no_gain
fine0,196,0,1,1,2,0.31894779274999996,66,66,no_gain
fine0,218,0,1,1,2,0.35194239199999994,66,64,keep
fine1,153,0,7,4,2,0.24196039449999995,64,64,no_gain
fine1,160,0,7,4,2,0.25295859425,64,64,no_gain
fine1,167,0,7,4,2,0.263956794,64,64,no_gain
fine1,174,0,7,4,2,0.27495499375,64,64,no_gain
fine1,181,0,7,4,2,0.2859531935,64,64,no_gain
fine1,188,0,7,4,2,0.29695139325,64,64,no_gain
fine1,195,0,7,4,2,0.30794959299999997,64,64,no_gain
fine1,202,0,7,4,2,0.31894779274999996,64,64,no_gain
fine0,153,0,4,20,2,0.24196039449999995,64,64,no_gain
fine0,160,0,4,20,2,0.25295859425,64,64,no_gain
fine0,167,0,4,20,2,0.263956794,64,64,no_gain
fine0,174,0,4,20,2,0.27495499375,64,64,no_gain
fine0,181,0,4,20,2,0.2859531935,64,64,no_gain
fine0,188,0,4,20,2,0.29695139325,64,64,no_gain
fine0,195,0,4,20,2,0.30794959299999997,64,64,no_gain
fine0,202,0,4,20,2,0.31894779274999996,64,64,no_gain
fine0,147,0,1,21,2,0.24196039449999995,64,64,no_gain
fine0,154,0,1,21,2,0.25295859425,64,64,no_gain
fine0,161,0,1,21,2,0.263956794,64,64,no_gain
fine0,168,0,1,21,2,0.27495499375,64,64,no_gain
fine0,175,0,1,21,2,0.2859531935,64,64,no_gain
fine0,182,0,1,21,2,0.29695139325,64,64,no_gain
fine0,189,0,1,21,2,0.30794959299999997,64,64,no_gain
fine0,196,0,1,21,2,0.31894779274999996,64,64,no_gain
fine1,147,0,5,17,2,0.24196039449999995,64,64,no_gain
fine1,154,0,5,17,2,0.25295859425,64,64,no_gain
fine1,161,0,5,17,2,0.263956794,64,64,no_gain
fine1,168,0,5,17,2,0.27495499375,64,64,no_gain
fine1,175,0,5,17,2,0.2859531935,64,64,no_gain
fine1,182,0,5,17,2,0.29695139325,64,64,no_gain
fine1,196,0,6,18,2,0.31894779274999996,64,64,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.0063342176617537105, "k": 7, "miss": 0.0, "plane": 0.24196039449999995, "residual": 0.006074464, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 153, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006308048782638215, "k": 7, "miss": 0.0, "plane": 0.25295859425, "residual": 0.00604395, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 160, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.0062791340237614846, "k": 7, "miss": 0.0, "plane": 0.263956794, "residual": 0.006013383, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 167, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006250219264884727, "k": 7, "miss": 0.0, "plane": 0.27495499375, "residual": 0.005982767, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 174, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006221304506008024, "k": 7, "miss": 0.0, "plane": 0.2859531935, "residual": 0.005952107, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 181, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006192389747131266, "k": 7, "miss": 0.0, "plane": 0.29695139325, "residual": 0.00592141, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 188, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.00616347498825448, "k": 7, "miss": 0.0, "plane": 0.30794959299999997, "residual": 0.005890677, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 195, "0"], "size": 21}
{"after": 64, "before": 64, "block": [7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.00613456022937775, "k": 7, "miss": 0.0, "plane": 0.31894779274999996, "residual": 0.005859915, "u": 4}], "decision": "no_gain", "n": 20, "ray": ["fine1", 202, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006141768060449637, "k": 4, "miss": 0.0, "plane": 0.24196039449999995, "residual": 0.006039778, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 153, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006158206939513772, "k": 4, "miss": 0.0, "plane": 0.25295859425, "residual": 0.006009433, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 160, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006174645818577851, "k": 4, "miss": 0.0, "plane": 0.263956794, "residual": 0.005979034, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 167, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006191084697642013, "k": 4, "miss": 0.0, "plane": 0.27495499375, "residual": 0.005948588, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 174, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006162417775691098, "k": 4, "miss": 0.0, "plane": 0.2859531935, "residual": 0.0059181, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 181, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.0061309609445906466, "k": 4, "miss": 0.0, "plane": 0.29695139325, "residual": 0.005887573, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 188, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006099504113490167, "k": 4, "miss": 0.0, "plane": 0.30794959299999997, "residual": 0.005857013, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 195, "0"], "size": 21}
{"after": 64, "before": 64, "block": [4], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.0060680472823897436, "k": 4, "miss": 0.0, "plane": 0.31894779274999996, "residual": 0.005826422, "u": 20}], "decision": "no_gain", "n": 20, "ray": ["fine0", 202, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006172040463973988, "k": 1, "miss": 0.0, "plane": 0.24196039449999995, "residual": 0.00604013, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 147, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006126741401510233, "k": 1, "miss": 0.0, "plane": 0.25295859425, "residual": 0.006009778, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 154, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006081442339046478, "k": 1, "miss": 0.0, "plane": 0.263956794, "residual": 0.005979372, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 161, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.006036143276582778, "k": 1, "miss": 0.0, "plane": 0.27495499375, "residual": 0.00594892, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 168, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.005990844214119051, "k": 1, "miss": 0.0, "plane": 0.2859531935, "residual": 0.005918426, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 175, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.005945545151655324, "k": 1, "miss": 0.0, "plane": 0.29695139325, "residual": 0.005887894, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 182, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.005900246089191569, "k": 1, "miss": 0.0, "plane": 0.30794959299999997, "residual": 0.005857329, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 189, "0"], "size": 21}
{"after": 64, "before": 64, "block": [1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.005854947026727841, "k": 1, "miss": 0.0, "plane": 0.31894779274999996, "residual": 0.005826733, "u": 21}], "decision": "no_gain", "n": 20, "ray": ["fine0", 196, "0"], "size": 21}
{"after": 52, "before": 64, "block": [5], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": false, "initial": 0.006122593175484192, "k": 5, "miss": 0.0, "plane": -0.10492735500000001, "residual": 0.0, "u": 17}], "decision": "keep", "n": 20, "ray": ["fine1", 147, "0"], "size": 21}
{"after": 48, "before": 52, "block": [7], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "short", "hit": false, "initial": 0.005890961798120126, "k": 7, "miss": 0.0, "plane": -0.10492735500000001, "residual": 0.0, "u": 18}], "decision": "keep", "n": 21, "ray": ["fine1", 189, "0"], "size": 22}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07jkqbxnw`. The render and geometry use this listing’s own scan.
