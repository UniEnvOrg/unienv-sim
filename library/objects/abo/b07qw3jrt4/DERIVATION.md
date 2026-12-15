# ABO B07QW3JRT4: amazonbasics gaming computer desk with storage for controller, headphone & speaker - blue

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 687 → 450. Baseline covered scan area 2.2234790 of 2.2900193 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,0,0,2,0.1182089961,687,687,no_gain
coarse0,13,span,0,0,2,0.2909759904,687,687,no_gain
coarse0,27,span,0,0,2,0.4819289841,687,687,no_gain
coarse0,42,span,0,0,2,0.6546959783999999,687,687,no_gain
fine0,0,span,0,0,2,0.02273249925,687,687,no_gain
fine0,7,span,0,0,2,0.0454649985,687,687,no_gain
fine0,14,span,0,0,2,0.06819749774999999,687,687,no_gain
fine0,22,span,0,0,2,0.090929997,687,687,no_gain
fine0,29,span,0,0,2,0.11366249625,687,687,no_gain
fine0,35,span,0,0,2,0.13639499549999998,687,687,no_gain
fine0,42,span,0,0,2,0.15912749475,687,687,no_gain
fine0,49,span,0,0,2,0.18185999399999997,687,687,no_gain
fine0,56,span,0,0,2,0.20459249324999998,687,687,no_gain
fine0,63,span,0,0,2,0.22732499249999996,687,687,no_gain
fine0,70,span,0,0,2,0.25005749174999997,687,687,no_gain
fine0,77,span,0,0,2,0.27278999099999995,687,687,no_gain
fine0,84,span,0,0,2,0.29552249025,687,687,no_gain
fine0,91,span,0,0,2,0.3182549895,687,687,no_gain
fine0,98,span,0,0,2,0.34098748874999996,687,687,no_gain
fine0,105,span,0,0,2,0.36371998799999994,687,687,no_gain
fine0,112,span,0,0,2,0.38645248725,687,687,no_gain
fine0,119,span,0,0,2,0.4091849865,687,687,no_gain
fine0,126,span,0,0,2,0.43191748574999994,687,687,no_gain
fine0,133,span,0,0,2,0.454649985,687,687,no_gain
fine0,140,span,0,0,2,0.4773824842499999,687,687,no_gain
fine0,147,span,0,0,2,0.5001149834999999,687,687,no_gain
fine0,154,span,0,0,2,0.5228474827499999,687,687,no_gain
fine0,161,span,0,0,2,0.5455799819999999,687,687,no_gain
fine0,168,span,0,0,2,0.56831248125,687,687,no_gain
fine0,175,span,0,0,2,0.5910449805,687,687,no_gain
fine0,182,span,0,0,2,0.61377747975,687,687,no_gain
fine0,189,span,0,0,2,0.636509979,687,687,no_gain
fine0,197,span,0,0,2,0.6592424782499999,687,687,no_gain
fine0,204,span,0,0,2,0.6819749774999999,687,687,no_gain
fine0,210,span,0,0,2,0.7047074767499999,687,687,no_gain
coarse0,0,span,46,46,2,0.1182089961,687,687,no_gain
coarse0,13,span,46,46,2,0.2909759904,687,687,no_gain
coarse0,27,span,46,46,2,0.4819289841,687,687,no_gain
coarse0,42,span,46,46,2,0.6546959783999999,687,687,no_gain
fine0,0,span,46,46,2,0.02273249925,687,687,no_gain
fine0,7,span,46,46,2,0.0454649985,687,687,no_gain
fine0,14,span,46,46,2,0.06819749774999999,687,687,no_gain
fine0,22,span,46,46,2,0.090929997,687,687,no_gain
fine0,29,span,46,46,2,0.11366249625,687,687,no_gain
fine0,35,span,46,46,2,0.13639499549999998,687,687,no_gain
fine0,42,span,46,46,2,0.15912749475,687,687,no_gain
fine0,49,span,46,46,2,0.18185999399999997,687,687,no_gain
fine0,56,span,46,46,2,0.20459249324999998,687,687,no_gain
fine0,63,span,46,46,2,0.22732499249999996,687,687,no_gain
fine0,70,span,46,46,2,0.25005749174999997,687,687,no_gain
fine0,77,span,46,46,2,0.27278999099999995,687,687,no_gain
fine0,84,span,46,46,2,0.29552249025,687,687,no_gain
fine0,91,span,46,46,2,0.3182549895,687,687,no_gain
fine0,98,span,46,46,2,0.34098748874999996,687,687,no_gain
fine0,105,span,46,46,2,0.36371998799999994,687,687,no_gain
fine0,112,span,46,46,2,0.38645248725,687,687,no_gain
fine0,119,span,46,46,2,0.4091849865,687,687,no_gain
fine0,126,span,46,46,2,0.43191748574999994,687,687,no_gain
fine0,133,span,46,46,2,0.454649985,687,687,no_gain
fine0,140,span,46,46,2,0.4773824842499999,687,687,no_gain
fine0,147,span,46,46,2,0.5001149834999999,687,687,no_gain
fine0,154,span,46,46,2,0.5228474827499999,687,687,no_gain
fine0,161,span,46,46,2,0.5455799819999999,687,687,no_gain
fine0,168,span,46,46,2,0.56831248125,687,687,no_gain
fine0,175,span,46,46,2,0.5910449805,687,687,no_gain
fine0,182,span,46,46,2,0.61377747975,687,687,no_gain
fine0,189,span,46,46,2,0.636509979,687,687,no_gain
fine0,197,span,46,46,2,0.6592424782499999,687,687,no_gain
coarse0,10,span,47,47,2,0.1182089961,687,687,no_gain
coarse0,23,span,47,47,2,0.2909759904,687,687,no_gain
coarse0,36,span,47,47,2,0.4819289841,687,687,no_gain
fine0,6,span,47,47,2,0.02273249925,687,687,no_gain
fine0,13,span,47,47,2,0.0454649985,687,687,no_gain
fine0,20,span,47,47,2,0.06819749774999999,687,687,no_gain
fine0,27,span,47,47,2,0.090929997,687,687,no_gain
fine0,34,span,47,47,2,0.11366249625,687,687,no_gain
fine0,41,span,47,47,2,0.13639499549999998,687,687,no_gain
fine0,48,span,47,47,2,0.15912749475,687,687,no_gain
fine0,55,span,47,47,2,0.18185999399999997,687,687,no_gain
fine0,62,span,47,47,2,0.20459249324999998,687,687,no_gain
fine0,69,span,47,47,2,0.22732499249999996,687,687,no_gain
fine0,76,span,47,47,2,0.25005749174999997,687,687,no_gain
fine0,83,span,47,47,2,0.27278999099999995,687,687,no_gain
fine0,90,span,47,47,2,0.29552249025,687,687,no_gain
fine0,97,span,47,47,2,0.3182549895,687,687,no_gain
fine0,104,span,47,47,2,0.34098748874999996,687,687,no_gain
fine0,111,span,47,47,2,0.36371998799999994,687,687,no_gain
fine0,118,span,47,47,2,0.38645248725,687,687,no_gain
fine0,125,span,47,47,2,0.4091849865,687,687,no_gain
fine0,132,span,47,47,2,0.43191748574999994,687,687,no_gain
fine0,139,span,47,47,2,0.454649985,687,687,no_gain
fine0,146,span,47,47,2,0.4773824842499999,687,687,no_gain
fine0,153,span,47,47,2,0.5001149834999999,687,687,no_gain
fine0,160,span,47,47,2,0.5228474827499999,687,687,no_gain
fine0,181,span,47,47,2,0.5910449805,687,687,no_gain
fine0,188,span,47,47,2,0.61377747975,687,687,no_gain
fine0,195,0,47,47,2,0.636509979,687,687,no_gain
fine1,230,span,5,5,2,0.75017247525,687,684,keep
fine1,230,0,6,49,2,0.75017247525,684,,degenerate
fine1,237,0,6,49,2,0.7729049745,684,684,no_gain
fine1,244,0,6,49,2,0.7956374737499999,684,684,no_gain
fine1,251,0,6,49,2,0.8183699729999999,684,684,no_gain
fine1,258,0,6,49,2,0.8411024722499999,684,684,no_gain
fine1,265,0,6,49,2,0.8638349714999999,684,684,no_gain
fine1,205,0,13,12,0,-0.12953999600000002,684,684,no_gain
fine1,206,0,13,12,0,0.0,684,684,no_gain
fine1,207,0,13,12,0,0.129539996,684,684,no_gain
fine1,205,1,16,15,0,-0.12953999600000002,684,682,keep
fine0,204,0,39,37,1,-0.11886000000000002,682,682,no_gain
fine0,205,0,39,37,1,-0.05943000000000001,682,682,no_gain
fine1,205,1,15,14,0,-0.12953999600000002,682,680,keep
fine1,125,0,1,1,2,0.4091849865,680,676,keep
fine1,119,0,3,2,2,0.4091849865,676,672,keep
fine0,203,0,9,6,1,-0.17829,672,671,keep
fine0,196,1,48,42,2,0.6592424782499999,671,671,no_gain
fine0,203,1,48,42,2,0.6819749774999999,671,671,no_gain
fine0,210,1,48,42,2,0.7047074767499999,671,671,no_gain
fine0,251,0,6,4,2,0.8183699729999999,671,668,keep
fine0,251,0,5,3,2,0.8183699729999999,668,662,keep
fine0,210,span,25,17,2,0.7047074767499999,662,662,no_gain
fine1,207,1,23,51,0,0.129539996,662,662,no_gain
fine1,205,1,19,13,0,-0.12953999600000002,662,662,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 657, "before": 662, "block": [0, 54], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.021130720533878655, "k": 0, "miss": 0.0, "plane": 0.1182089961, "residual": 0.0, "u": 0}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.021089167327330405, "k": 54, "miss": 0.0, "plane": 0.1182089961, "residual": 0.0, "u": 46}], "decision": "keep", "n": 56, "ray": ["coarse0", 0, "span"], "size": 58}
{"after": 576, "before": 657, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.02108917756895279, "k": 0, "miss": 0.0, "plane": -0.124803, "residual": 0.0, "u": 66}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.021089177570951856, "k": 1, "miss": 0.0, "plane": -0.124803, "residual": 0.0, "u": 67}], "decision": "keep", "n": 58, "ray": ["coarse0", 3, "span"], "size": 60}
{"after": 468, "before": 576, "block": [2, 3, 58], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.021089205140647937, "k": 2, "miss": 0.0, "plane": 0.2909759904, "residual": 0.0, "u": 68}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.021089205140647937, "k": 3, "miss": 0.0, "plane": 0.2909759904, "residual": 0.0, "u": 69}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.021089282052766473, "k": 58, "miss": 0.0, "plane": 0.2909759904, "residual": 0.0, "u": 65}], "decision": "keep", "n": 60, "ray": ["coarse0", 16, "span"], "size": 63}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.021089230637926004, "k": 4, "miss": 0.0, "plane": 2.7755575615628914e-17, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.021089228950702532, "k": 5, "miss": 0.0, "plane": 2.7755575615628914e-17, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 19, "span"], "size": 65}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.021089245669768664, "k": 4, "miss": 0.0, "plane": 0.04160100000000003, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.021089242453081747, "k": 5, "miss": 0.0, "plane": 0.04160100000000003, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 20, "span"], "size": 65}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.021089260701611323, "k": 4, "miss": 0.0, "plane": 0.08320200000000003, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02108925595546096, "k": 5, "miss": 0.0, "plane": 0.08320200000000003, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 21, "span"], "size": 65}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.021089275733453983, "k": 4, "miss": 0.0, "plane": 0.12480300000000003, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.021089269457839954, "k": 5, "miss": 0.0, "plane": 0.12480300000000003, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 22, "span"], "size": 65}
{"before": 468, "block": [4, 5, 62], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.021089290765296642, "k": 4, "miss": 0.0, "plane": 0.16640400000000002, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02108928296021917, "k": 5, "miss": 0.0, "plane": 0.16640400000000002, "residual": 0.0, "u": 75}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.04778263639928787, "k": 62, "miss": 0.0, "plane": 0.2909759904, "residual": 0.0, "u": 47}], "decision": "budget", "n": 63, "ray": ["coarse0", 23, "span"], "size": 66}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.02108926446687609, "k": 5, "miss": 0.0, "plane": 0.4819289841, "residual": 0.0, "u": 75}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.021089267137009315, "k": 61, "miss": 0.0, "plane": 0.4819289841, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 30, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02108930116340746, "k": 5, "miss": 0.0, "plane": -0.041601, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.021089292029738332, "k": 61, "miss": 0.0, "plane": -0.041601, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 31, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.021089337859938828, "k": 5, "miss": 0.0, "plane": 2.7755575615628914e-17, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02108927856165435, "k": 61, "miss": 0.0, "plane": 2.7755575615628914e-17, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 32, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.021089374556469975, "k": 5, "miss": 0.0, "plane": 0.04160100000000003, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02108926509357037, "k": 61, "miss": 0.0, "plane": 0.04160100000000003, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 33, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.021089408892322137, "k": 5, "miss": 0.0, "plane": 0.08320200000000003, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.021089251625486388, "k": 61, "miss": 0.0, "plane": 0.08320200000000003, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 34, "span"], "size": 65}
{"before": 468, "block": [5, 62], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02108941012778498, "k": 5, "miss": 0.0, "plane": 0.16640400000000002, "residual": 0.0, "u": 75}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.03343925234984557, "k": 62, "miss": 0.0, "plane": 0.4819289841, "residual": 0.02108922, "u": 47}], "decision": "budget", "n": 63, "ray": ["coarse0", 36, "span"], "size": 65}
{"after": 450, "before": 468, "block": [5], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.02108928858647907, "k": 5, "miss": 0.0, "plane": 0.6546959783999999, "residual": 0.0, "u": 75}], "decision": "keep", "n": 63, "ray": ["coarse0", 47, "span"], "size": 64}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qx2bydh`. The render and geometry use this listing’s own scan.
