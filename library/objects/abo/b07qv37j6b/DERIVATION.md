# ABO B07QV37J6B: amazonbasics gaming computer desk with storage for controller, headphone & speaker - red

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

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 687 → 450. Baseline covered scan area 2.1819446 of 2.2475316 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,0,0,2,0.11863629310000001,687,687,no_gain
coarse0,13,span,0,0,2,0.29202779840000004,687,687,no_gain
coarse0,27,span,0,0,2,0.48367104110000003,687,687,no_gain
coarse0,42,span,0,0,2,0.6570625464000001,687,687,no_gain
fine0,0,span,0,0,2,0.02281467175,687,687,no_gain
fine0,7,span,0,0,2,0.0456293435,687,687,no_gain
fine0,14,span,0,0,2,0.06844401525,687,687,no_gain
fine0,22,span,0,0,2,0.091258687,687,687,no_gain
fine0,29,span,0,0,2,0.11407335875,687,687,no_gain
fine0,35,span,0,0,2,0.1368880305,687,687,no_gain
fine0,42,span,0,0,2,0.15970270225,687,687,no_gain
fine0,49,span,0,0,2,0.18251737399999998,687,687,no_gain
fine0,56,span,0,0,2,0.20533204575,687,687,no_gain
fine0,63,span,0,0,2,0.22814671749999998,687,687,no_gain
fine0,70,span,0,0,2,0.25096138925,687,687,no_gain
fine0,77,span,0,0,2,0.273776061,687,687,no_gain
fine0,84,span,0,0,2,0.29659073275000003,687,687,no_gain
fine0,91,span,0,0,2,0.3194054045,687,687,no_gain
fine0,98,span,0,0,2,0.34222007625,687,687,no_gain
fine0,105,span,0,0,2,0.36503474799999996,687,687,no_gain
fine0,112,span,0,0,2,0.38784941975000004,687,687,no_gain
fine0,119,span,0,0,2,0.41066409150000005,687,687,no_gain
fine0,126,span,0,0,2,0.43347876325,687,687,no_gain
fine0,133,span,0,0,2,0.456293435,687,687,no_gain
fine0,140,span,0,0,2,0.47910810674999993,687,687,no_gain
fine0,147,span,0,0,2,0.5019227785,687,687,no_gain
fine0,154,span,0,0,2,0.52473745025,687,687,no_gain
fine0,161,span,0,0,2,0.547552122,687,687,no_gain
fine0,168,span,0,0,2,0.57036679375,687,687,no_gain
fine0,175,span,0,0,2,0.5931814655000001,687,687,no_gain
fine0,182,span,0,0,2,0.61599613725,687,687,no_gain
fine0,189,span,0,0,2,0.638810809,687,687,no_gain
fine0,197,span,0,0,2,0.66162548075,687,687,no_gain
fine0,204,span,0,0,2,0.6844401525,687,687,no_gain
fine0,210,span,0,0,2,0.70725482425,687,687,no_gain
coarse0,0,span,46,46,2,0.11863629310000001,687,687,no_gain
coarse0,13,span,46,46,2,0.29202779840000004,687,687,no_gain
coarse0,27,span,46,46,2,0.48367104110000003,687,687,no_gain
coarse0,42,span,46,46,2,0.6570625464000001,687,687,no_gain
fine0,0,span,46,46,2,0.02281467175,687,687,no_gain
fine0,7,span,46,46,2,0.0456293435,687,687,no_gain
fine0,14,span,46,46,2,0.06844401525,687,687,no_gain
fine0,22,span,46,46,2,0.091258687,687,687,no_gain
fine0,29,span,46,46,2,0.11407335875,687,687,no_gain
fine0,35,span,46,46,2,0.1368880305,687,687,no_gain
fine0,42,span,46,46,2,0.15970270225,687,687,no_gain
fine0,49,span,46,46,2,0.18251737399999998,687,687,no_gain
fine0,56,span,46,46,2,0.20533204575,687,687,no_gain
fine0,63,span,46,46,2,0.22814671749999998,687,687,no_gain
fine0,70,span,46,46,2,0.25096138925,687,687,no_gain
fine0,77,span,46,46,2,0.273776061,687,687,no_gain
fine0,84,span,46,46,2,0.29659073275000003,687,687,no_gain
fine0,91,span,46,46,2,0.3194054045,687,687,no_gain
fine0,98,span,46,46,2,0.34222007625,687,687,no_gain
fine0,105,span,46,46,2,0.36503474799999996,687,687,no_gain
fine0,112,span,46,46,2,0.38784941975000004,687,687,no_gain
fine0,119,span,46,46,2,0.41066409150000005,687,687,no_gain
fine0,126,span,46,46,2,0.43347876325,687,687,no_gain
fine0,133,span,46,46,2,0.456293435,687,687,no_gain
fine0,140,span,46,46,2,0.47910810674999993,687,687,no_gain
fine0,147,span,46,46,2,0.5019227785,687,687,no_gain
fine0,154,span,46,46,2,0.52473745025,687,687,no_gain
fine0,161,span,46,46,2,0.547552122,687,687,no_gain
fine0,168,span,46,46,2,0.57036679375,687,687,no_gain
fine0,175,span,46,46,2,0.5931814655000001,687,687,no_gain
fine0,182,span,46,46,2,0.61599613725,687,687,no_gain
fine0,189,span,46,46,2,0.638810809,687,687,no_gain
fine0,197,span,46,46,2,0.66162548075,687,687,no_gain
coarse0,10,span,47,47,2,0.11863629310000001,687,687,no_gain
coarse0,23,span,47,47,2,0.29202779840000004,687,687,no_gain
coarse0,36,span,47,47,2,0.48367104110000003,687,687,no_gain
fine0,6,span,47,47,2,0.02281467175,687,687,no_gain
fine0,13,span,47,47,2,0.0456293435,687,687,no_gain
fine0,20,span,47,47,2,0.06844401525,687,687,no_gain
fine0,27,span,47,47,2,0.091258687,687,687,no_gain
fine0,34,span,47,47,2,0.11407335875,687,687,no_gain
fine0,41,span,47,47,2,0.1368880305,687,687,no_gain
fine0,48,span,47,47,2,0.15970270225,687,687,no_gain
fine0,55,span,47,47,2,0.18251737399999998,687,687,no_gain
fine0,62,span,47,47,2,0.20533204575,687,687,no_gain
fine0,69,span,47,47,2,0.22814671749999998,687,687,no_gain
fine0,76,span,47,47,2,0.25096138925,687,687,no_gain
fine0,83,span,47,47,2,0.273776061,687,687,no_gain
fine0,90,span,47,47,2,0.29659073275000003,687,687,no_gain
fine0,97,span,47,47,2,0.3194054045,687,687,no_gain
fine0,104,span,47,47,2,0.34222007625,687,687,no_gain
fine0,111,span,47,47,2,0.36503474799999996,687,687,no_gain
fine0,118,span,47,47,2,0.38784941975000004,687,687,no_gain
fine0,125,span,47,47,2,0.41066409150000005,687,687,no_gain
fine0,132,span,47,47,2,0.43347876325,687,687,no_gain
fine0,139,span,47,47,2,0.456293435,687,687,no_gain
fine0,146,span,47,47,2,0.47910810674999993,687,687,no_gain
fine0,153,span,47,47,2,0.5019227785,687,687,no_gain
fine0,160,span,47,47,2,0.52473745025,687,687,no_gain
fine0,181,span,47,47,2,0.5931814655000001,687,687,no_gain
fine0,188,span,47,47,2,0.61599613725,687,687,no_gain
fine0,195,1,47,47,2,0.638810809,687,687,no_gain
fine1,230,span,5,5,2,0.75288416775,687,684,keep
fine1,237,0,6,49,2,0.7756988395000001,684,684,no_gain
fine1,244,0,6,49,2,0.79851351125,684,684,no_gain
fine1,251,0,6,49,2,0.821328183,684,684,no_gain
fine1,258,0,6,49,2,0.84414285475,684,684,no_gain
fine1,265,0,6,49,2,0.8669575265,684,684,no_gain
fine1,205,0,13,12,0,-0.127964597,684,684,no_gain
fine1,206,0,13,12,0,0.0,684,684,no_gain
fine1,207,0,13,12,0,0.12796459699999999,684,684,no_gain
fine1,205,1,15,14,0,-0.127964597,684,682,keep
fine0,204,1,38,36,1,-0.11754363799999999,682,682,no_gain
fine0,205,1,38,36,1,-0.058771818999999996,682,682,no_gain
fine1,205,1,17,15,0,-0.127964597,682,680,keep
fine1,125,0,1,1,2,0.41066409150000005,680,676,keep
fine1,119,0,3,2,2,0.41066409150000005,676,672,keep
fine0,203,0,9,6,1,-0.17631545699999998,672,671,keep
fine0,196,1,48,42,2,0.66162548075,671,671,no_gain
fine0,203,1,48,42,2,0.6844401525,671,671,no_gain
fine0,210,1,48,42,2,0.70725482425,671,671,no_gain
fine0,251,0,6,4,2,0.821328183,671,668,keep
fine0,251,0,5,3,2,0.821328183,668,662,keep
fine1,207,1,21,51,0,0.12796459699999999,662,662,no_gain
fine1,205,1,19,13,0,-0.127964597,662,662,no_gain
fine0,210,span,25,17,2,0.70725482425,662,662,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 657, "before": 662, "block": [0, 54], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.020875420916581233, "k": 0, "miss": 0.0, "plane": 0.11863629310000001, "residual": 0.0, "u": 0}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.02083276773413445, "k": 54, "miss": 0.0, "plane": 0.11863629310000001, "residual": 0.0, "u": 46}], "decision": "keep", "n": 56, "ray": ["coarse0", 0, "span"], "size": 58}
{"after": 576, "before": 657, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.02083287182063573, "k": 0, "miss": 0.0, "plane": -0.12342081989999998, "residual": 0.0, "u": 66}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020832784882685418, "k": 1, "miss": 0.0, "plane": -0.12342081989999998, "residual": 0.0, "u": 67}], "decision": "keep", "n": 58, "ray": ["coarse0", 3, "span"], "size": 60}
{"after": 468, "before": 576, "block": [2, 3, 58], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.02083273955564252, "k": 2, "miss": 0.0, "plane": 0.29202779840000004, "residual": 0.0, "u": 68}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.02083281410774196, "k": 3, "miss": 0.0, "plane": 0.29202779840000004, "residual": 0.0, "u": 69}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.020832789042299904, "k": 58, "miss": 0.0, "plane": 0.29202779840000004, "residual": 0.0, "u": 65}], "decision": "keep", "n": 60, "ray": ["coarse0", 16, "span"], "size": 63}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.020832690390307357, "k": 4, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02083269039654878, "k": 5, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 19, "span"], "size": 65}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.02083270158594505, "k": 4, "miss": 0.0, "plane": 0.04114027330000003, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02083270159218642, "k": 5, "miss": 0.0, "plane": 0.04114027330000003, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 20, "span"], "size": 65}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.020832712781582607, "k": 4, "miss": 0.0, "plane": 0.0822805466, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.02083271278782406, "k": 5, "miss": 0.0, "plane": 0.0822805466, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 21, "span"], "size": 65}
{"before": 468, "block": [4, 5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.020832723977220274, "k": 4, "miss": 0.0, "plane": 0.12342081989999998, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.0208327239834617, "k": 5, "miss": 0.0, "plane": 0.12342081989999998, "residual": 0.0, "u": 75}], "decision": "budget", "n": 63, "ray": ["coarse0", 22, "span"], "size": 65}
{"before": 468, "block": [4, 5, 62], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.02083273517285794, "k": 4, "miss": 0.0, "plane": 0.1645610932, "residual": 0.0, "u": 74}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020832735179099338, "k": 5, "miss": 0.0, "plane": 0.1645610932, "residual": 0.0, "u": 75}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.04720154072758742, "k": 62, "miss": 0.0, "plane": 0.29202779840000004, "residual": 0.0, "u": 47}], "decision": "budget", "n": 63, "ray": ["coarse0", 23, "span"], "size": 66}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.020832782137948286, "k": 5, "miss": 0.0, "plane": 0.48367104110000003, "residual": 0.0, "u": 75}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.02083285582044292, "k": 61, "miss": 0.0, "plane": 0.48367104110000003, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 30, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.0208328366132102, "k": 5, "miss": 0.0, "plane": -0.041140273299999974, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020832848602557297, "k": 61, "miss": 0.0, "plane": -0.041140273299999974, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 31, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02083284505816771, "k": 5, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020832841384671674, "k": 61, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 32, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02083285350312522, "k": 5, "miss": 0.0, "plane": 0.04114027330000003, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020832834166786274, "k": 61, "miss": 0.0, "plane": 0.04114027330000003, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 33, "span"], "size": 65}
{"before": 468, "block": [5, 61], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.020832861948082843, "k": 5, "miss": 0.0, "plane": 0.0822805466, "residual": 0.0, "u": 75}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020832826948900873, "k": 61, "miss": 0.0, "plane": 0.0822805466, "residual": 0.0, "u": 73}], "decision": "budget", "n": 63, "ray": ["coarse0", 34, "span"], "size": 65}
{"before": 468, "block": [5, 62], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.02083280079085123, "k": 5, "miss": 0.0, "plane": 0.1645610932, "residual": 0.0, "u": 75}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.0342020049745424, "k": 62, "miss": 0.0, "plane": 0.48367104110000003, "residual": 0.020832783, "u": 47}], "decision": "budget", "n": 63, "ray": ["coarse0", 36, "span"], "size": 65}
{"after": 450, "before": 468, "block": [5], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.020832755659991514, "k": 5, "miss": 0.0, "plane": 0.6570625464000001, "residual": 0.0, "u": 75}], "decision": "keep", "n": 63, "ray": ["coarse0", 47, "span"], "size": 64}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qx2bydh`. The render and geometry use this listing’s own scan.
