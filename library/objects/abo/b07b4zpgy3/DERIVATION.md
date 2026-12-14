# ABO B07B4ZPGY3: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 26.9432910 of 26.9432910 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 669.53 cm² (1.880%), +z late 521.49 cm² (1.464%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1883, "before": 3713, "decision": "split", "index": 48, "plane": [0, 0.2292353249999998], "source_area_m2": 0.4913006302683963, "source_faces": 399, "view": "+z"}
{"after": 3703, "before": 3713, "decision": "add", "index": 48, "source_area_m2": 0.005193610279582503, "source_faces": 2, "view": "+z"}
{"after": 1873, "before": 3703, "decision": "split", "index": 49, "plane": [0, 0.2292353249999998], "source_area_m2": 0.4913006302683963, "source_faces": 399, "view": "+z"}
{"after": 3702, "before": 3703, "decision": "add", "index": 49, "source_area_m2": 0.0004080882903909671, "source_faces": 1, "view": "+z"}
{"after": 1872, "before": 3702, "decision": "split", "index": 50, "plane": [0, 0.2292353249999998], "source_area_m2": 0.4913006302683963, "source_faces": 399, "view": "+z"}
{"after": 2888, "before": 3702, "decision": "split", "index": 50, "plane": [0, -0.19422943499999995], "source_area_m2": 0.15593544076415466, "source_faces": 86, "view": "+z"}
{"after": 2327, "before": 3702, "decision": "split", "index": 50, "plane": [1, 0.17797541499999966], "source_area_m2": 0.33536518950424166, "source_faces": 333, "view": "+z"}
{"after": 3410, "before": 3702, "decision": "split", "index": 50, "plane": [0, -0.40596181499999967], "source_area_m2": 0.06922163868123218, "source_faces": 38, "view": "+z"}
{"after": 3180, "before": 3702, "decision": "split", "index": 50, "plane": [0, 0.01750294499999993], "source_area_m2": 0.08671380208292248, "source_faces": 64, "view": "+z"}
{"after": 3214, "before": 3702, "decision": "split", "index": 50, "plane": [1, -0.13203939750000016], "source_area_m2": 0.0741523234545721, "source_faces": 65, "view": "+z"}
{"after": 1695, "before": 3702, "decision": "add", "index": 50, "source_area_m2": 0.2612128660496696, "source_faces": 280, "view": "+z"}
{"after": 881, "before": 1695, "decision": "split", "index": 51, "plane": [0, -0.1647177149999999], "source_area_m2": 0.162197553618919, "source_faces": 78, "view": "+z"}
{"after": 1207, "before": 1695, "decision": "split", "index": 51, "plane": [1, -0.12054147500000013], "source_area_m2": 0.07734683750223122, "source_faces": 62, "view": "+z"}
{"after": 1386, "before": 1695, "decision": "split", "index": 51, "plane": [0, 0.7848226149999994], "source_area_m2": 0.06437905314500485, "source_faces": 68, "view": "+z"}
{"after": 1607, "before": 1695, "decision": "add", "index": 51, "source_area_m2": 0.012777433459366806, "source_faces": 18, "view": "+z"}
{"after": 793, "before": 1607, "decision": "split", "index": 52, "plane": [0, -0.1647177149999999], "source_area_m2": 0.16219755361891902, "source_faces": 78, "view": "+z"}
{"after": 1119, "before": 1607, "decision": "split", "index": 52, "plane": [1, -0.12054147500000013], "source_area_m2": 0.07734683750223123, "source_faces": 62, "view": "+z"}
{"after": 1302, "before": 1607, "decision": "split", "index": 52, "plane": [0, 0.7848226149999994], "source_area_m2": 0.06415711938105086, "source_faces": 65, "view": "+z"}
{"after": 1606, "before": 1607, "decision": "add", "index": 52, "source_area_m2": 0.0002859667534263953, "source_faces": 1, "view": "+z"}
{"after": 792, "before": 1606, "decision": "split", "index": 53, "plane": [0, -0.1647177149999999], "source_area_m2": 0.16219755361891902, "source_faces": 78, "view": "+z"}
{"after": 1118, "before": 1606, "decision": "split", "index": 53, "plane": [1, -0.12054147500000013], "source_area_m2": 0.07734683750223123, "source_faces": 62, "view": "+z"}
{"after": 1302, "before": 1606, "decision": "split", "index": 53, "plane": [0, 0.7848226149999994], "source_area_m2": 0.06415711938105086, "source_faces": 65, "view": "+z"}
{"after": 1284, "before": 1606, "decision": "split", "index": 53, "plane": [0, -0.39120595499999966], "source_area_m2": 0.07500366487877602, "source_faces": 46, "view": "+z"}
{"after": 1114, "before": 1606, "decision": "split", "index": 53, "plane": [0, 0.061770525], "source_area_m2": 0.08719388874014296, "source_faces": 48, "view": "+z"}
{"after": 1376, "before": 1606, "decision": "split", "index": 53, "plane": [1, -0.2812978425], "source_area_m2": 0.03950629156100624, "source_faces": 36, "view": "+z"}
{"after": 1348, "before": 1606, "decision": "add", "index": 53, "source_area_m2": 0.037840545941225004, "source_faces": 32, "view": "+z"}
{"after": 534, "before": 1348, "decision": "split", "index": 54, "plane": [0, -0.1647177149999999], "source_area_m2": 0.162197553618919, "source_faces": 78, "view": "+z"}
{"after": 1044, "before": 1348, "decision": "split", "index": 54, "plane": [0, 0.7848226149999994], "source_area_m2": 0.06415711938105086, "source_faces": 65, "view": "+z"}
{"after": 1118, "before": 1348, "decision": "split", "index": 54, "plane": [1, -0.28067014500000004], "source_area_m2": 0.039585734362453606, "source_faces": 34, "view": "+z"}
{"after": 1026, "before": 1348, "decision": "split", "index": 54, "plane": [0, -0.39120595499999966], "source_area_m2": 0.07500366487877602, "source_faces": 46, "view": "+z"}
{"after": 856, "before": 1348, "decision": "split", "index": 54, "plane": [0, 0.061770525], "source_area_m2": 0.08719388874014297, "source_faces": 48, "view": "+z"}
{"after": 1243, "before": 1348, "decision": "split", "index": 54, "plane": [0, 0.6483549349999994], "source_area_m2": 0.0279865798563685, "source_faces": 21, "view": "+z"}
{"after": 1149, "before": 1348, "decision": "add", "index": 54, "source_area_m2": 0.03617053952468236, "source_faces": 52, "view": "+z"}
{"after": 335, "before": 1149, "decision": "split", "index": 55, "plane": [0, -0.1647177149999999], "source_area_m2": 0.16219755361891902, "source_faces": 78, "view": "+z"}
{"after": 919, "before": 1149, "decision": "split", "index": 55, "plane": [1, -0.28067014500000004], "source_area_m2": 0.03958573436245361, "source_faces": 34, "view": "+z"}
{"after": 1044, "before": 1149, "decision": "split", "index": 55, "plane": [0, 0.6571960749999995], "source_area_m2": 0.028314431686930788, "source_faces": 18, "view": "+z"}
{"after": 827, "before": 1149, "decision": "split", "index": 55, "plane": [0, -0.39120595499999966], "source_area_m2": 0.07500366487877602, "source_faces": 46, "view": "+z"}
{"after": 657, "before": 1149, "decision": "split", "index": 55, "plane": [0, 0.061770525], "source_area_m2": 0.08719388874014296, "source_faces": 48, "view": "+z"}
{"after": 1039, "before": 1149, "decision": "split", "index": 55, "plane": [2, 0.5806565299999996], "source_area_m2": 0.020119669727823173, "source_faces": 23, "view": "+z"}
{"after": 1029, "before": 1149, "decision": "add", "index": 55, "source_area_m2": 0.019466064634630437, "source_faces": 23, "view": "+z"}
{"after": 215, "before": 1029, "decision": "split", "index": 56, "plane": [0, -0.1647177149999999], "source_area_m2": 0.16219755361891897, "source_faces": 78, "view": "+z"}
{"after": 924, "before": 1029, "decision": "split", "index": 56, "plane": [0, 0.6571960749999995], "source_area_m2": 0.028314431686930788, "source_faces": 18, "view": "+z"}
{"after": 919, "before": 1029, "decision": "add", "index": 56, "source_area_m2": 0.02071650355599766, "source_faces": 19, "view": "+z"}
{"after": 105, "before": 919, "decision": "split", "index": 57, "plane": [0, -0.1647177149999999], "source_area_m2": 0.162197553618919, "source_faces": 78, "view": "+z"}
{"after": 814, "before": 919, "decision": "split", "index": 57, "plane": [0, 0.6571960749999995], "source_area_m2": 0.028314431686930788, "source_faces": 18, "view": "+z"}
{"after": 597, "before": 919, "decision": "split", "index": 57, "plane": [0, -0.39120595499999966], "source_area_m2": 0.07500366487877602, "source_faces": 46, "view": "+z"}
{"after": 427, "before": 919, "decision": "split", "index": 57, "plane": [0, 0.061770525], "source_area_m2": 0.08719388874014296, "source_faces": 48, "view": "+z"}
{"after": 870, "before": 919, "decision": "add", "index": 57, "source_area_m2": 0.014313712991877324, "source_faces": 13, "view": "+z"}
{"after": 56, "before": 870, "decision": "split", "index": 58, "plane": [0, -0.1647177149999999], "source_area_m2": 0.162197553618919, "source_faces": 78, "view": "+z"}
{"after": 814, "before": 870, "decision": "add", "index": 58, "source_area_m2": 0.014269313424592027, "source_faces": 10, "view": "+z"}
{"after": 0, "before": 814, "decision": "split", "index": 59, "plane": [0, -0.1647177149999999], "source_area_m2": 0.16219755361891894, "source_faces": 78, "view": "+z"}
{"after": 492, "before": 814, "decision": "split", "index": 59, "plane": [0, -0.39120595499999966], "source_area_m2": 0.07500366487877601, "source_faces": 46, "view": "+z"}
{"after": 322, "before": 814, "decision": "split", "index": 59, "plane": [0, 0.061770525], "source_area_m2": 0.08719388874014294, "source_faces": 48, "view": "+z"}
{"after": 707, "before": 814, "decision": "add", "index": 59, "source_area_m2": 0.030527300681364552, "source_faces": 22, "view": "+z"}
{"after": 0, "before": 707, "decision": "split", "index": 60, "plane": [0, -0.06979932999999991], "source_area_m2": 0.13648098329352415, "source_faces": 67, "view": "+z"}
{"after": 382, "before": 707, "decision": "add", "index": 60, "source_area_m2": 0.06790108799166882, "source_faces": 44, "view": "+z"}
{"after": 0, "before": 382, "decision": "add", "index": 61, "source_area_m2": 0.06755833845880403, "source_faces": 34, "view": "+z"}
{"after": 766, "before": 2892, "decision": "split", "index": 62, "plane": [0, 0.06166058500000001], "source_area_m2": 0.27761424737101914, "source_faces": 258, "view": "+z"}
{"after": 2556, "before": 2892, "decision": "split", "index": 62, "plane": [1, 0.026353004999999756], "source_area_m2": 0.04779599222684889, "source_faces": 40, "view": "+z"}
{"after": 2625, "before": 2892, "decision": "add", "index": 62, "source_area_m2": 0.031379038318614404, "source_faces": 41, "view": "+z"}
{"after": 499, "before": 2625, "decision": "split", "index": 63, "plane": [0, 0.06166058500000001], "source_area_m2": 0.2776142473710191, "source_faces": 258, "view": "+z"}
{"after": 2289, "before": 2625, "decision": "split", "index": 63, "plane": [1, 0.026353004999999756], "source_area_m2": 0.04779599222684889, "source_faces": 40, "view": "+z"}
{"after": 2582, "before": 2625, "decision": "add", "index": 63, "source_area_m2": 0.007963276782706336, "source_faces": 11, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 5 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
