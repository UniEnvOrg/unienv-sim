# ABO B08DW4FPM7: amazonbasics multipurpose rolling cart, desk extender - black

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 18 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 37 → 55 (budget 64). Lost through-rays and signed premature hits: 755 → 0. Baseline covered scan area 1.9484877 of 1.9511928 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,0,4,4,2,0.057119491499999994,755,755,no_gain
fine0,21,0,4,4,2,0.076159322,755,755,no_gain
fine0,35,0,4,4,2,0.11423898299999999,755,755,no_gain
fine0,42,0,4,4,2,0.13327881349999998,755,755,no_gain
fine0,49,0,4,4,2,0.15231864399999998,755,755,no_gain
fine0,56,0,4,4,2,0.17135847449999997,755,755,no_gain
fine0,63,0,4,4,2,0.19039830499999996,755,755,no_gain
fine0,70,0,4,4,2,0.20943813549999996,755,755,no_gain
fine0,77,0,4,4,2,0.22847796599999998,755,755,no_gain
fine0,84,0,4,4,2,0.2475177965,755,755,no_gain
fine0,91,0,4,4,2,0.26655762699999996,755,755,no_gain
fine0,98,0,4,4,2,0.2855974575,755,755,no_gain
fine0,105,0,4,4,2,0.30463728799999995,755,755,no_gain
fine0,112,0,4,4,2,0.32367711849999997,755,755,no_gain
fine0,119,0,4,4,2,0.342716949,755,755,no_gain
fine0,126,0,4,4,2,0.36175677949999996,755,755,no_gain
fine0,133,0,4,4,2,0.38079661,755,755,no_gain
fine0,140,0,4,4,2,0.3998364404999999,755,755,no_gain
fine0,147,0,4,4,2,0.4188762709999999,755,755,no_gain
fine0,154,0,4,4,2,0.43791610149999993,755,755,no_gain
fine0,161,0,4,4,2,0.45695593199999995,755,755,no_gain
fine0,168,0,4,4,2,0.4759957625,755,755,no_gain
fine0,182,0,4,4,2,0.5140754234999999,755,755,no_gain
fine0,189,0,4,4,2,0.5331152539999999,755,755,no_gain
fine0,196,0,4,4,2,0.5521550845,755,755,no_gain
fine0,203,0,4,4,2,0.571194915,755,755,no_gain
fine0,210,0,4,4,2,0.5902347454999999,755,755,no_gain
fine0,217,0,4,4,2,0.6092745759999999,755,755,no_gain
fine0,224,0,4,4,2,0.6283144064999999,755,755,no_gain
fine0,231,0,4,4,2,0.6473542369999999,755,755,no_gain
fine0,238,0,4,4,2,0.6663940675,755,755,no_gain
fine0,245,0,4,4,2,0.6854338979999999,755,755,no_gain
fine0,252,0,4,4,2,0.7044737284999999,755,755,no_gain
fine0,259,0,4,4,2,0.7235135589999999,755,755,no_gain
fine0,14,1,3,3,2,0.057119491499999994,755,755,no_gain
fine0,21,1,3,3,2,0.076159322,755,755,no_gain
fine0,35,1,3,3,2,0.11423898299999999,755,755,no_gain
fine0,42,1,3,3,2,0.13327881349999998,755,755,no_gain
fine0,49,1,3,3,2,0.15231864399999998,755,755,no_gain
fine0,56,1,3,3,2,0.17135847449999997,755,755,no_gain
fine0,63,1,3,3,2,0.19039830499999996,755,755,no_gain
fine0,70,1,3,3,2,0.20943813549999996,755,755,no_gain
fine0,77,1,3,3,2,0.22847796599999998,755,755,no_gain
fine0,84,1,3,3,2,0.2475177965,755,755,no_gain
fine0,91,1,3,3,2,0.26655762699999996,755,755,no_gain
fine0,98,1,3,3,2,0.2855974575,755,755,no_gain
fine0,105,1,3,3,2,0.30463728799999995,755,755,no_gain
fine0,112,1,3,3,2,0.32367711849999997,755,755,no_gain
fine0,119,1,3,3,2,0.342716949,755,755,no_gain
fine0,126,1,3,3,2,0.36175677949999996,755,755,no_gain
fine0,133,1,3,3,2,0.38079661,755,755,no_gain
fine0,140,1,3,3,2,0.3998364404999999,755,755,no_gain
fine0,147,1,3,3,2,0.4188762709999999,755,755,no_gain
fine0,154,1,3,3,2,0.43791610149999993,755,755,no_gain
fine0,161,1,3,3,2,0.45695593199999995,755,755,no_gain
fine0,168,1,3,3,2,0.4759957625,755,755,no_gain
fine0,182,1,3,3,2,0.5140754234999999,755,755,no_gain
fine0,189,1,3,3,2,0.5331152539999999,755,755,no_gain
fine0,196,1,3,3,2,0.5521550845,755,755,no_gain
fine0,203,1,3,3,2,0.571194915,755,755,no_gain
fine0,210,1,3,3,2,0.5902347454999999,755,755,no_gain
fine0,217,1,3,3,2,0.6092745759999999,755,755,no_gain
fine0,224,1,3,3,2,0.6283144064999999,755,755,no_gain
fine0,231,1,3,3,2,0.6473542369999999,755,755,no_gain
fine0,238,1,3,3,2,0.6663940675,755,755,no_gain
fine0,245,1,3,3,2,0.6854338979999999,755,755,no_gain
fine0,252,1,3,3,2,0.7044737284999999,755,755,no_gain
fine0,259,1,3,3,2,0.7235135589999999,755,755,no_gain
fine1,201,1,12,12,0,0.10410939599999998,755,754,keep
fine1,184,1,11,11,0,-0.052054698,754,753,keep
depth-x,16647,early,9,41,2,0.5123807789005236,4502,3509,keep
depth+x,16647,early,3,43,2,0.5123807789005236,3509,2522,keep
depth+x,20520,early,9,60,2,0.6280153515706807,2522,2014,keep
depth-x,20520,early,17,58,2,0.6280153515706807,2014,1509,keep
depth-x,21457,early,12,62,2,0.6599145440314136,1509,1164,keep
depth+x,21457,early,4,64,2,0.6599145440314136,752,408,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 312, "before": 753, "block": [3, 4], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.017549072433803103, "k": 3, "miss": 0.0, "plane": -0.15586379999999997, "residual": 0.0, "u": 3}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.017549122187871996, "k": 4, "miss": 0.0, "plane": -0.15586379999999997, "residual": 0.0, "u": 4}], "decision": "keep", "n": 39, "ray": ["fine0", 14, "0"], "size": 41}
{"after": 250, "before": 312, "block": [4, 6], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.017576208963765105, "k": 4, "miss": 0.0, "plane": 0.19039830499999996, "residual": 0.0, "u": 44}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.017576240561426655, "k": 6, "miss": 0.0, "plane": 0.19039830499999996, "residual": 0.0, "u": 42}], "decision": "keep", "n": 41, "ray": ["fine0", 69, "0"], "size": 43}
{"after": 196, "before": 250, "block": [5, 8], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.017599501761017988, "k": 5, "miss": 0.0, "plane": 0.30463728799999995, "residual": 0.0, "u": 48}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.017599517718366577, "k": 8, "miss": 0.0, "plane": 0.30463728799999995, "residual": 0.0, "u": 46}], "decision": "keep", "n": 43, "ray": ["fine0", 111, "0"], "size": 45}
{"after": 156, "before": 196, "block": [6, 10], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.01761891174402308, "k": 6, "miss": 0.0, "plane": 0.3998364404999999, "residual": 0.0, "u": 52}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.01761891519798125, "k": 10, "miss": 0.0, "plane": 0.3998364404999999, "residual": 0.0, "u": 50}], "decision": "keep", "n": 45, "ray": ["fine0", 146, "0"], "size": 47}
{"after": 5, "before": 156, "block": [7, 12], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.017634440056255474, "k": 7, "miss": 0.0, "plane": 0.15586379999999997, "residual": 0.0, "u": 56}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.01763443466179275, "k": 12, "miss": 0.0, "plane": 0.15586379999999997, "residual": 0.0, "u": 54}], "decision": "keep", "n": 47, "ray": ["fine0", 174, "0"], "size": 49}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -x early 358.71 cm² (54.059%), +x early 357.92 cm² (53.939%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b08dw41h2g`. Built from own scan with independently fitted collider.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
