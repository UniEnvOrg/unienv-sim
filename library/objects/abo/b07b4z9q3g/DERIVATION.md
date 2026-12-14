# ABO B07B4Z9Q3G: cream bed with upholstered headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

61 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 11 → 61 (budget 64). Lost through-rays and signed premature hits: 13 → 13. Baseline covered scan area 19.2012857 of 19.2501594 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 512.88 cm² (1.289%), +z late 475.72 cm² (1.196%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1429, "before": 2595, "decision": "split", "index": 11, "plane": [1, -0.31260515999999994], "source_area_m2": 0.110377414309296, "source_faces": 138, "view": "+z"}
{"after": 1538, "before": 2595, "decision": "split", "index": 11, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218135, "source_faces": 117, "view": "+z"}
{"after": 2486, "before": 2595, "decision": "add", "index": 11, "source_area_m2": 0.02040768800906852, "source_faces": 3, "view": "+z"}
{"after": 1320, "before": 2486, "decision": "split", "index": 12, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741430929598, "source_faces": 138, "view": "+z"}
{"after": 1429, "before": 2486, "decision": "split", "index": 12, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218135, "source_faces": 117, "view": "+z"}
{"after": 2416, "before": 2486, "decision": "add", "index": 12, "source_area_m2": 0.013434441510355544, "source_faces": 2, "view": "+z"}
{"after": 1250, "before": 2416, "decision": "split", "index": 13, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741430929601, "source_faces": 138, "view": "+z"}
{"after": 1359, "before": 2416, "decision": "split", "index": 13, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218135, "source_faces": 117, "view": "+z"}
{"after": 2309, "before": 2416, "decision": "add", "index": 13, "source_area_m2": 0.01337433250785295, "source_faces": 2, "view": "+z"}
{"after": 1143, "before": 2309, "decision": "split", "index": 14, "plane": [1, -0.31260515999999994], "source_area_m2": 0.110377414309296, "source_faces": 138, "view": "+z"}
{"after": 1252, "before": 2309, "decision": "split", "index": 14, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218135, "source_faces": 117, "view": "+z"}
{"after": 2255, "before": 2309, "decision": "add", "index": 14, "source_area_m2": 0.006802560898488296, "source_faces": 2, "view": "+z"}
{"after": 1089, "before": 2255, "decision": "split", "index": 15, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741430929598, "source_faces": 138, "view": "+z"}
{"after": 1198, "before": 2255, "decision": "split", "index": 15, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218134, "source_faces": 117, "view": "+z"}
{"after": 2221, "before": 2255, "decision": "add", "index": 15, "source_area_m2": 0.003777719655052001, "source_faces": 2, "view": "+z"}
{"after": 1055, "before": 2221, "decision": "split", "index": 16, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741430929598, "source_faces": 138, "view": "+z"}
{"after": 1164, "before": 2221, "decision": "split", "index": 16, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218137, "source_faces": 117, "view": "+z"}
{"after": 2220, "before": 2221, "decision": "add", "index": 16, "source_area_m2": 0.00018296405820745462, "source_faces": 1, "view": "+z"}
{"after": 1054, "before": 2220, "decision": "split", "index": 17, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741430929598, "source_faces": 138, "view": "+z"}
{"after": 1163, "before": 2220, "decision": "split", "index": 17, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218137, "source_faces": 117, "view": "+z"}
{"after": 1385, "before": 2220, "decision": "split", "index": 17, "plane": [1, -0.7052789425], "source_area_m2": 0.06633941830781778, "source_faces": 117, "view": "+z"}
{"after": 1889, "before": 2220, "decision": "add", "index": 17, "source_area_m2": 0.04403799600147819, "source_faces": 35, "view": "+z"}
{"after": 832, "before": 1889, "decision": "split", "index": 18, "plane": [0, 0.176502585], "source_area_m2": 0.08593024983218135, "source_faces": 117, "view": "+z"}
{"after": 1054, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.66955708], "source_area_m2": 0.07090140896983801, "source_faces": 111, "view": "+z"}
{"after": 1609, "before": 1889, "decision": "split", "index": 18, "plane": [0, -0.14246843750000002], "source_area_m2": 0.034213171668893864, "source_faces": 45, "view": "+z"}
{"after": 1112, "before": 1889, "decision": "split", "index": 18, "plane": [0, 0.4954736075], "source_area_m2": 0.051717078163287494, "source_faces": 80, "view": "+z"}
{"after": 1401, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760063760865, "source_faces": 83, "view": "+z"}
{"after": 1542, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.4553592575], "source_area_m2": 0.034063808332229356, "source_faces": 40, "view": "+z"}
{"after": 1795, "before": 1889, "decision": "add", "index": 18, "source_area_m2": 0.014721713572173155, "source_faces": 20, "view": "+z"}
{"after": 960, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.66955708], "source_area_m2": 0.07090140896983801, "source_faces": 111, "view": "+z"}
{"after": 847, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.322474235], "source_area_m2": 0.06923734318114783, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1795, "decision": "split", "index": 19, "plane": [0, -0.1163822], "source_area_m2": 0.0023161160358078996, "source_faces": 2, "view": "+z"}
{"after": 1307, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760063760865, "source_faces": 83, "view": "+z"}
{"after": 1448, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.4553592575], "source_area_m2": 0.034063808332229356, "source_faces": 40, "view": "+z"}
{"after": 1488, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.0764890375], "source_area_m2": 0.0293155165670527, "source_faces": 41, "view": "+z"}
{"after": 1154, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.5684594325], "source_area_m2": 0.03992182661409512, "source_faces": 73, "view": "+z"}
{"after": 1788, "before": 1795, "decision": "add", "index": 19, "source_area_m2": 0.001183044387940629, "source_faces": 3, "view": "+z"}
{"after": 953, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.66955708], "source_area_m2": 0.07090140896983801, "source_faces": 111, "view": "+z"}
{"after": 840, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.322474235], "source_area_m2": 0.06923734318114783, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1788, "decision": "split", "index": 20, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 1300, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760063760865, "source_faces": 83, "view": "+z"}
{"after": 1441, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.4553592575], "source_area_m2": 0.034063808332229356, "source_faces": 40, "view": "+z"}
{"after": 1481, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.0764890375], "source_area_m2": 0.0293155165670527, "source_faces": 41, "view": "+z"}
{"after": 1147, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.5684594325], "source_area_m2": 0.03992182661409512, "source_faces": 73, "view": "+z"}
{"after": 1782, "before": 1788, "decision": "add", "index": 20, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 947, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.66955708], "source_area_m2": 0.07090140896983801, "source_faces": 111, "view": "+z"}
{"after": 834, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.322474235], "source_area_m2": 0.06923734318114783, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1782, "decision": "split", "index": 21, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 1294, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760063760865, "source_faces": 83, "view": "+z"}
{"after": 1435, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.4553592575], "source_area_m2": 0.034063808332229356, "source_faces": 40, "view": "+z"}
{"after": 1475, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.0764890375], "source_area_m2": 0.0293155165670527, "source_faces": 41, "view": "+z"}
{"after": 1141, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.5684594325], "source_area_m2": 0.03992182661409512, "source_faces": 73, "view": "+z"}
{"after": 1782, "before": 1782, "decision": "no_gain", "index": 21, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 1780, "before": 1782, "decision": "split", "index": 21, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 1534, "before": 1782, "decision": "add", "index": 21, "source_area_m2": 0.01821607969459787, "source_faces": 55, "view": "+z"}
{"after": 589, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.322474235], "source_area_m2": 0.06923734318114783, "source_faces": 98, "view": "+z"}
{"after": 947, "before": 1534, "decision": "split", "index": 22, "plane": [1, -0.5620489000000001], "source_area_m2": 0.052625561741124136, "source_faces": 60, "view": "+z"}
{"after": 1532, "before": 1534, "decision": "split", "index": 22, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 1227, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.0764890375], "source_area_m2": 0.0293155165670527, "source_faces": 41, "view": "+z"}
{"after": 896, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.5684594325], "source_area_m2": 0.03992182661409512, "source_faces": 73, "view": "+z"}
{"after": 1184, "before": 1534, "decision": "add", "index": 22, "source_area_m2": 0.026102920894601235, "source_faces": 44, "view": "+z"}
{"after": 239, "before": 1184, "decision": "split", "index": 23, "plane": [0, 0.322474235], "source_area_m2": 0.06923734318114784, "source_faces": 98, "view": "+z"}
{"after": 947, "before": 1184, "decision": "add", "index": 23, "source_area_m2": 0.028043484235965574, "source_faces": 25, "view": "+z"}
{"after": 2, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.322474235], "source_area_m2": 0.06923734318114783, "source_faces": 98, "view": "+z"}
{"after": 945, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 640, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.0764890375], "source_area_m2": 0.0293155165670527, "source_faces": 41, "view": "+z"}
{"after": 309, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.5684594325], "source_area_m2": 0.03992182661409512, "source_faces": 73, "view": "+z"}
{"after": 947, "before": 947, "decision": "no_gain", "index": 24, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 945, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 851, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.046503561250000006], "source_area_m2": 0.011644143037880606, "source_faces": 18, "view": "+z"}
{"after": 736, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.19948163624999998], "source_area_m2": 0.017671373529172096, "source_faces": 31, "view": "+z"}
{"after": 658, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.44546683374999996], "source_area_m2": 0.019472465071718174, "source_faces": 46, "view": "+z"}
{"after": 598, "before": 947, "decision": "add", "index": 24, "source_area_m2": 0.02044936154237695, "source_faces": 39, "view": "+z"}
{"after": 2, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.20777341500000002], "source_area_m2": 0.04999939335562046, "source_faces": 68, "view": "+z"}
{"after": 596, "before": 598, "decision": "split", "index": 25, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 403, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.019138627500000005], "source_area_m2": 0.01934747246474866, "source_faces": 26, "view": "+z"}
{"after": 197, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.39640820250000003], "source_area_m2": 0.030651920890871803, "source_faces": 50, "view": "+z"}
{"after": 598, "before": 598, "decision": "no_gain", "index": 25, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 596, "before": 598, "decision": "split", "index": 25, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 534, "before": 598, "decision": "add", "index": 25, "source_area_m2": 0.008255844772659194, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.289198835], "source_area_m2": 0.04217464453433868, "source_faces": 59, "view": "+z"}
{"after": 532, "before": 534, "decision": "split", "index": 26, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 331, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.1412767575], "source_area_m2": 0.017584832594140898, "source_faces": 32, "view": "+z"}
{"after": 205, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.4371209125], "source_area_m2": 0.024589811940197784, "source_faces": 43, "view": "+z"}
{"after": 534, "before": 534, "decision": "no_gain", "index": 26, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 532, "before": 534, "decision": "split", "index": 26, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 454, "before": 534, "decision": "add", "index": 26, "source_area_m2": 0.007632788804578505, "source_faces": 13, "view": "+z"}
{"after": 2, "before": 454, "decision": "split", "index": 27, "plane": [0, 0.34879678000000003], "source_area_m2": 0.03528502560960401, "source_faces": 51, "view": "+z"}
{"after": 452, "before": 454, "decision": "split", "index": 27, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 261, "before": 454, "decision": "split", "index": 27, "plane": [0, 0.23067367500000002], "source_area_m2": 0.01746517037950655, "source_faces": 31, "view": "+z"}
{"after": 195, "before": 454, "decision": "add", "index": 27, "source_area_m2": 0.017819855230097457, "source_faces": 34, "view": "+z"}
{"after": 2, "before": 195, "decision": "split", "index": 28, "plane": [0, 0.24458424], "source_area_m2": 0.018582100702172647, "source_faces": 25, "view": "+z"}
{"after": 193, "before": 195, "decision": "split", "index": 28, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 116, "before": 195, "decision": "add", "index": 28, "source_area_m2": 0.006861963223804949, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 116, "decision": "split", "index": 29, "plane": [0, 0.298967995], "source_area_m2": 0.01315818085904288, "source_faces": 18, "view": "+z"}
{"after": 114, "before": 116, "decision": "split", "index": 29, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 60, "before": 116, "decision": "add", "index": 29, "source_area_m2": 0.006417694622001762, "source_faces": 17, "view": "+z"}
{"after": 12, "before": 60, "decision": "add", "index": 30, "source_area_m2": 0.005443569428240363, "source_faces": 9, "view": "+z"}
{"after": 2, "before": 12, "decision": "add", "index": 31, "source_area_m2": 0.0033441309937194247, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 32, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 32, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 1865, "before": 2407, "decision": "add", "index": 32, "source_area_m2": 0.29579536412393076, "source_faces": 93, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 33, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 33, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 33, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 33, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 33, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 844, "before": 1865, "decision": "split", "index": 33, "plane": [1, 0.47889505500000007], "source_area_m2": 0.09809457357109025, "source_faces": 141, "view": "+z"}
{"after": 1810, "before": 1865, "decision": "split", "index": 33, "plane": [2, 1.073097675], "source_area_m2": 0.07743215809725698, "source_faces": 23, "view": "+z"}
{"after": 1101, "before": 1865, "decision": "split", "index": 33, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150482, "source_faces": 99, "view": "+z"}
{"after": 1845, "before": 1865, "decision": "add", "index": 33, "source_area_m2": 0.04457531038865383, "source_faces": 10, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 34, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 34, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 34, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 34, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 34, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 824, "before": 1845, "decision": "split", "index": 34, "plane": [1, 0.47889505500000007], "source_area_m2": 0.09809457357109025, "source_faces": 141, "view": "+z"}
{"after": 1790, "before": 1845, "decision": "split", "index": 34, "plane": [2, 1.073097675], "source_area_m2": 0.07743215809725698, "source_faces": 23, "view": "+z"}
{"after": 1081, "before": 1845, "decision": "split", "index": 34, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150482, "source_faces": 99, "view": "+z"}
{"after": 1844, "before": 1845, "decision": "split", "index": 34, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1844, "before": 1845, "decision": "split", "index": 34, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1839, "before": 1845, "decision": "split", "index": 34, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1844, "before": 1845, "decision": "add", "index": 34, "source_area_m2": 2.0975747595397668e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 35, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 35, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 35, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 35, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 35, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 824, "before": 1844, "decision": "split", "index": 35, "plane": [1, 0.47889505500000007], "source_area_m2": 0.09809457357109026, "source_faces": 141, "view": "+z"}
{"after": 1789, "before": 1844, "decision": "split", "index": 35, "plane": [2, 1.073097675], "source_area_m2": 0.07743215809725698, "source_faces": 23, "view": "+z"}
{"after": 1080, "before": 1844, "decision": "split", "index": 35, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150482, "source_faces": 99, "view": "+z"}
{"after": 1843, "before": 1844, "decision": "split", "index": 35, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1843, "before": 1844, "decision": "split", "index": 35, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1838, "before": 1844, "decision": "split", "index": 35, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1618, "before": 1844, "decision": "add", "index": 35, "source_area_m2": 0.027413399095117766, "source_faces": 28, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 36, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 36, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 36, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 36, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 36, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 1563, "before": 1618, "decision": "split", "index": 36, "plane": [2, 1.073097675], "source_area_m2": 0.07743215809725701, "source_faces": 23, "view": "+z"}
{"after": 827, "before": 1618, "decision": "split", "index": 36, "plane": [0, -0.52739167], "source_area_m2": 0.07103758717140078, "source_faces": 120, "view": "+z"}
{"after": 854, "before": 1618, "decision": "split", "index": 36, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150482, "source_faces": 99, "view": "+z"}
{"after": 1617, "before": 1618, "decision": "split", "index": 36, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1617, "before": 1618, "decision": "split", "index": 36, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1612, "before": 1618, "decision": "split", "index": 36, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1600, "before": 1618, "decision": "add", "index": 36, "source_area_m2": 0.030258373503776057, "source_faces": 10, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 37, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 37, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 37, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 37, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 37, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 809, "before": 1600, "decision": "split", "index": 37, "plane": [0, -0.52739167], "source_area_m2": 0.07103758717140077, "source_faces": 120, "view": "+z"}
{"after": 836, "before": 1600, "decision": "split", "index": 37, "plane": [0, 0.499838295], "source_area_m2": 0.054342515171504825, "source_faces": 99, "view": "+z"}
{"after": 1566, "before": 1600, "decision": "add", "index": 37, "source_area_m2": 0.027567806989651465, "source_faces": 13, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 38, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 38, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 38, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 38, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 38, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 775, "before": 1566, "decision": "split", "index": 38, "plane": [0, -0.52739167], "source_area_m2": 0.07103758717140077, "source_faces": 120, "view": "+z"}
{"after": 802, "before": 1566, "decision": "split", "index": 38, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150482, "source_faces": 99, "view": "+z"}
{"after": 1565, "before": 1566, "decision": "split", "index": 38, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1565, "before": 1566, "decision": "split", "index": 38, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1563, "before": 1566, "decision": "add", "index": 38, "source_area_m2": 0.004790584175757537, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 39, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 39, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 39, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 772, "before": 1563, "decision": "split", "index": 39, "plane": [0, -0.52739167], "source_area_m2": 0.07103758717140078, "source_faces": 120, "view": "+z"}
{"after": 799, "before": 1563, "decision": "split", "index": 39, "plane": [0, 0.499838295], "source_area_m2": 0.054342515171504825, "source_faces": 99, "view": "+z"}
{"after": 1562, "before": 1563, "decision": "split", "index": 39, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1562, "before": 1563, "decision": "split", "index": 39, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1557, "before": 1563, "decision": "split", "index": 39, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 876, "before": 1563, "decision": "split", "index": 39, "plane": [1, 0.74240449], "source_area_m2": 0.06033349736978737, "source_faces": 110, "view": "+z"}
{"after": 1456, "before": 1563, "decision": "add", "index": 39, "source_area_m2": 0.010704089801613413, "source_faces": 16, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 40, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 40, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 40, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 40, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 40, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 769, "before": 1456, "decision": "split", "index": 40, "plane": [1, 0.74240449], "source_area_m2": 0.05951924941257126, "source_faces": 106, "view": "+z"}
{"after": 692, "before": 1456, "decision": "split", "index": 40, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150481, "source_faces": 99, "view": "+z"}
{"after": 1455, "before": 1456, "decision": "split", "index": 40, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1455, "before": 1456, "decision": "split", "index": 40, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1450, "before": 1456, "decision": "split", "index": 40, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1448, "before": 1456, "decision": "add", "index": 40, "source_area_m2": 0.0005978236533806363, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 41, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 41, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 41, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 41, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 41, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 769, "before": 1448, "decision": "split", "index": 41, "plane": [1, 0.74240449], "source_area_m2": 0.05951924941257125, "source_faces": 106, "view": "+z"}
{"after": 684, "before": 1448, "decision": "split", "index": 41, "plane": [0, 0.499838295], "source_area_m2": 0.05434251517150481, "source_faces": 99, "view": "+z"}
{"after": 1447, "before": 1448, "decision": "split", "index": 41, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1447, "before": 1448, "decision": "split", "index": 41, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1442, "before": 1448, "decision": "split", "index": 41, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1250, "before": 1448, "decision": "add", "index": 41, "source_area_m2": 0.018161815812318096, "source_faces": 20, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 42, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 42, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 42, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 42, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 42, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 486, "before": 1250, "decision": "split", "index": 42, "plane": [0, 0.499838295], "source_area_m2": 0.054342515171504825, "source_faces": 99, "view": "+z"}
{"after": 772, "before": 1250, "decision": "split", "index": 42, "plane": [1, 0.84007883], "source_area_m2": 0.0432691416530428, "source_faces": 92, "view": "+z"}
{"after": 1249, "before": 1250, "decision": "split", "index": 42, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1249, "before": 1250, "decision": "split", "index": 42, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1244, "before": 1250, "decision": "split", "index": 42, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1035, "before": 1250, "decision": "split", "index": 42, "plane": [0, 0.33297731249999996], "source_area_m2": 0.020142765282150404, "source_faces": 32, "view": "+z"}
{"after": 705, "before": 1250, "decision": "add", "index": 42, "source_area_m2": 0.03419974988935442, "source_faces": 79, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 43, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 43, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 43, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 43, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 43, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 227, "before": 705, "decision": "split", "index": 43, "plane": [1, 0.84007883], "source_area_m2": 0.04326914165304279, "source_faces": 92, "view": "+z"}
{"after": 490, "before": 705, "decision": "split", "index": 43, "plane": [0, 0.34465101499999995], "source_area_m2": 0.02127150775134567, "source_faces": 28, "view": "+z"}
{"after": 704, "before": 705, "decision": "split", "index": 43, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 704, "before": 705, "decision": "split", "index": 43, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 700, "before": 705, "decision": "split", "index": 43, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 699, "before": 705, "decision": "split", "index": 43, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 620, "before": 705, "decision": "add", "index": 43, "source_area_m2": 0.0086708150054602, "source_faces": 18, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 44, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 44, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 44, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 44, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 44, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 250, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.67335045], "source_area_m2": 0.03629149412019102, "source_faces": 83, "view": "+z"}
{"after": 405, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.34465101499999995], "source_area_m2": 0.021271507751345675, "source_faces": 28, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 614, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 318, "before": 620, "decision": "split", "index": 44, "plane": [1, 0.911114455], "source_area_m2": 0.02501791753675918, "source_faces": 73, "view": "+z"}
{"after": 529, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.592362445], "source_area_m2": 0.011273576583431843, "source_faces": 18, "view": "+z"}
{"after": 554, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.25538367249999994], "source_area_m2": 0.00843697196859941, "source_faces": 16, "view": "+z"}
{"after": 471, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.43391835749999996], "source_area_m2": 0.012834535782746261, "source_faces": 24, "view": "+z"}
{"after": 620, "before": 620, "decision": "no_gain", "index": 44, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 620, "before": 620, "decision": "no_gain", "index": 44, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 620, "before": 620, "decision": "no_gain", "index": 44, "source_area_m2": 0.0003956107892476843, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.5583175], "source_area_m2": 0.0011808900113905371, "source_faces": 2, "view": "+z"}
{"after": 618, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.5581722849999999], "source_area_m2": 0.0007140037990653764, "source_faces": 2, "view": "+z"}
{"after": 616, "before": 620, "decision": "add", "index": 44, "source_area_m2": 0.0002395134033355671, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 45, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 45, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 45, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 45, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 45, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 250, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.67335045], "source_area_m2": 0.03629149412019102, "source_faces": 83, "view": "+z"}
{"after": 401, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.34465101499999995], "source_area_m2": 0.021271507751345675, "source_faces": 28, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 611, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 614, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 318, "before": 616, "decision": "split", "index": 45, "plane": [1, 0.911114455], "source_area_m2": 0.02501791753675918, "source_faces": 73, "view": "+z"}
{"after": 525, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.592362445], "source_area_m2": 0.011273576583431843, "source_faces": 18, "view": "+z"}
{"after": 550, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.25538367249999994], "source_area_m2": 0.00843697196859941, "source_faces": 16, "view": "+z"}
{"after": 467, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.43391835749999996], "source_area_m2": 0.012834535782746261, "source_faces": 24, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.0003956107892476843, "source_faces": 1, "view": "+z"}
{"after": 611, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.5583175], "source_area_m2": 0.0011808900113905371, "source_faces": 2, "view": "+z"}
{"after": 614, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.5581722849999999], "source_area_m2": 0.0007140037990653764, "source_faces": 2, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.0002395134033355671, "source_faces": 1, "view": "+z"}
{"after": 544, "before": 616, "decision": "add", "index": 45, "source_area_m2": 0.008122186768325884, "source_faces": 19, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 46, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 46, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 46, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 46, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 46, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 223, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.6728629150000001], "source_area_m2": 0.029435923842044152, "source_faces": 74, "view": "+z"}
{"after": 329, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.34465101499999995], "source_area_m2": 0.02127150775134567, "source_faces": 28, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 539, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 542, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.7629937499999999], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 314, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.7536071525000001], "source_area_m2": 0.018190994279603558, "source_faces": 64, "view": "+z"}
{"after": 453, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.5921186775], "source_area_m2": 0.0112449295624406, "source_faces": 18, "view": "+z"}
{"after": 478, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.25538367249999994], "source_area_m2": 0.00843697196859941, "source_faces": 16, "view": "+z"}
{"after": 395, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.43391835749999996], "source_area_m2": 0.012834535782746261, "source_faces": 24, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0003956107892476843, "source_faces": 1, "view": "+z"}
{"after": 539, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.5583175], "source_area_m2": 0.0011808900113905371, "source_faces": 2, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 542, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.5581722849999999], "source_area_m2": 0.0007140037990653764, "source_faces": 2, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0002395134033355671, "source_faces": 1, "view": "+z"}
{"after": 373, "before": 544, "decision": "add", "index": 46, "source_area_m2": 0.013188947813929328, "source_faces": 61, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 47, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 47, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 47, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 47, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 47, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 158, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.34465101499999995], "source_area_m2": 0.02127150775134567, "source_faces": 28, "view": "+z"}
{"after": 223, "before": 373, "decision": "split", "index": 47, "plane": [0, -0.64781561], "source_area_m2": 0.016977700248355043, "source_faces": 19, "view": "+z"}
{"after": 372, "before": 373, "decision": "split", "index": 47, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 372, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 368, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 372, "before": 373, "decision": "split", "index": 47, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 307, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.25538367249999994], "source_area_m2": 0.008436971968599409, "source_faces": 16, "view": "+z"}
{"after": 224, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.43391835749999996], "source_area_m2": 0.012834535782746261, "source_faces": 24, "view": "+z"}
{"after": 296, "before": 373, "decision": "add", "index": 47, "source_area_m2": 0.007705281859733159, "source_faces": 16, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 48, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 48, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 48, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 48, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 48, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 81, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.34465101499999995], "source_area_m2": 0.021271507751345668, "source_faces": 28, "view": "+z"}
{"after": 223, "before": 296, "decision": "split", "index": 48, "plane": [0, -0.585429755], "source_area_m2": 0.010432187791211328, "source_faces": 12, "view": "+z"}
{"after": 295, "before": 296, "decision": "split", "index": 48, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 295, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 291, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 295, "before": 296, "decision": "split", "index": 48, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 230, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.25538367249999994], "source_area_m2": 0.00843697196859941, "source_faces": 16, "view": "+z"}
{"after": 147, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.43391835749999996], "source_area_m2": 0.012834535782746261, "source_faces": 24, "view": "+z"}
{"after": 243, "before": 296, "decision": "add", "index": 48, "source_area_m2": 0.007431232244863957, "source_faces": 14, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 49, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 49, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 49, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 49, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 49, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 28, "before": 243, "decision": "split", "index": 49, "plane": [0, 0.34465101499999995], "source_area_m2": 0.021271507751345668, "source_faces": 28, "view": "+z"}
{"after": 242, "before": 243, "decision": "split", "index": 49, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 242, "before": 243, "decision": "split", "index": 49, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 223, "before": 243, "decision": "add", "index": 49, "source_area_m2": 0.003011432326729381, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 50, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 50, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 50, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 50, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 50, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 8, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.34465101499999995], "source_area_m2": 0.021271507751345668, "source_faces": 28, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 218, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 157, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.25538367249999994], "source_area_m2": 0.008436971968599409, "source_faces": 16, "view": "+z"}
{"after": 74, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.43391835749999996], "source_area_m2": 0.012834535782746261, "source_faces": 24, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.0003956107892476843, "source_faces": 1, "view": "+z"}
{"after": 218, "before": 223, "decision": "split", "index": 50, "plane": [2, 0.5583175], "source_area_m2": 0.0011808900113905371, "source_faces": 2, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 213, "before": 223, "decision": "add", "index": 50, "source_area_m2": 0.002164697306809392, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 51, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 51, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 51, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 51, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 51, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 8, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.3714976], "source_area_m2": 0.019430385694644007, "source_faces": 26, "view": "+z"}
{"after": 212, "before": 213, "decision": "split", "index": 51, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 212, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 208, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 212, "before": 213, "decision": "split", "index": 51, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 133, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.29565355], "source_area_m2": 0.009368668969778223, "source_faces": 14, "view": "+z"}
{"after": 88, "before": 213, "decision": "add", "index": 51, "source_area_m2": 0.010061716724865784, "source_faces": 24, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 52, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 52, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 52, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 52, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 52, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 8, "before": 88, "decision": "split", "index": 52, "plane": [0, 0.29761057999999996], "source_area_m2": 0.009743536405658598, "source_faces": 11, "view": "+z"}
{"after": 87, "before": 88, "decision": "split", "index": 52, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 87, "before": 88, "decision": "split", "index": 52, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 83, "before": 88, "decision": "split", "index": 52, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 87, "before": 88, "decision": "split", "index": 52, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 69, "before": 88, "decision": "add", "index": 52, "source_area_m2": 0.002204817934858541, "source_faces": 6, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 53, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 53, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 53, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 53, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 53, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 8, "before": 69, "decision": "split", "index": 53, "plane": [0, 0.323867935], "source_area_m2": 0.007932611899768642, "source_faces": 9, "view": "+z"}
{"after": 68, "before": 69, "decision": "split", "index": 53, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 68, "before": 69, "decision": "split", "index": 53, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 64, "before": 69, "decision": "split", "index": 53, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 68, "before": 69, "decision": "split", "index": 53, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 48, "before": 69, "decision": "split", "index": 53, "plane": [2, 0.5871072847271903], "source_area_m2": 0.002638426309707755, "source_faces": 3, "view": "+z"}
{"after": 29, "before": 69, "decision": "add", "index": 53, "source_area_m2": 0.005294185590060889, "source_faces": 12, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 54, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 54, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 54, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 54, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 54, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 28, "before": 29, "decision": "split", "index": 54, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 28, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 24, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 28, "before": 29, "decision": "split", "index": 54, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.29863827], "source_area_m2": 0.0011353898130742964, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 29, "decision": "add", "index": 54, "source_area_m2": 0.0006388957233076846, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 55, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 55, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 55, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 55, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 55, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 17, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.29863827], "source_area_m2": 0.0011353898130742964, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.0003956107892476843, "source_faces": 1, "view": "+z"}
{"after": 17, "before": 22, "decision": "split", "index": 55, "plane": [2, 0.5583175], "source_area_m2": 0.0011808900113905371, "source_faces": 2, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.285710535], "source_area_m2": 0.0002855214587277109, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 22, "decision": "add", "index": 55, "source_area_m2": 0.0008498683543465871, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 56, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 56, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 56, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 56, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 56, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.7265472399999999], "source_area_m2": 0.0015765008006382202, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.29863827], "source_area_m2": 0.0011353898130742964, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0003956107892476843, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.5583175], "source_area_m2": 0.0011808900113905371, "source_faces": 2, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.285710535], "source_area_m2": 0.0002855214587277109, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0008498683543465871, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.28540413750000004], "source_area_m2": 0.0002249199179075967, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.59760094], "source_area_m2": 0.0006718459631778874, "source_faces": 2, "view": "+z"}
{"before": 16, "decision": "degenerate", "index": 56, "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, -0.5389873199999999], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.5389715475], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.538960925], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"before": 16, "decision": "degenerate", "index": 56, "source_area_m2": 0.0007867625279155837, "source_faces": 3, "view": "+z"}
{"after": 11, "before": 16, "decision": "add", "index": 56, "source_area_m2": 0.0003941274834749546, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 57, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 57, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 57, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 57, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 57, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.29863827], "source_area_m2": 0.0011353898130742964, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.285710535], "source_area_m2": 0.0002855214587277109, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.0008498683543465871, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.28540413750000004], "source_area_m2": 0.0002249199179075967, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.59760094], "source_area_m2": 0.0006718459631778874, "source_faces": 2, "view": "+z"}
{"before": 11, "decision": "degenerate", "index": 57, "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, -0.5389873199999999], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.5389715475], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.538960925], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.5481204528725461], "source_area_m2": 0.00022625758714311855, "source_faces": 2, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 7.541919571437199e-05, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 7.13803646819278e-05, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "add", "index": 57, "source_area_m2": 0.0002141410940457832, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 58, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 58, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 58, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 58, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 58, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 3, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.28540413750000004], "source_area_m2": 0.0002249199179075967, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.59760094], "source_area_m2": 0.0006718459631778874, "source_faces": 2, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, -0.5389873199999999], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.5389715475], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.538960925], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.5481204528725461], "source_area_m2": 0.00022625758714311855, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 7.541919571437199e-05, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 5.622997947689967e-05, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.5892109336399742], "source_area_m2": 0.00016868993843069751, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.3112617525], "source_area_m2": 0.00044634294573884197, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.00022550301743904532, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0012174388796907486, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.9285758725], "source_area_m2": 0.0012175919971882327, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [1, 0.9117307499999999], "source_area_m2": 0.00015048705073873855, "source_faces": 3, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 7.577053640438001e-05, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.00011212934430244976, "source_faces": 3, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 5.6560594128247746e-05, "source_faces": 3, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 0.00022320390936106063, "source_faces": 4, "view": "+z"}
{"after": 7, "before": 10, "decision": "add", "index": 58, "source_area_m2": 0.00022313903637778134, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 59, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 59, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 59, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 59, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 59, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, -0.56804168], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 3, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.28540413750000004], "source_area_m2": 0.0002249199179075967, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.59760094], "source_area_m2": 0.0006718459631778874, "source_faces": 2, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, -0.5389873199999999], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.5389715475], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.538960925], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.5481204528725461], "source_area_m2": 0.00022625758714311855, "source_faces": 2, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 7.541919571437199e-05, "source_faces": 1, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 5.622997947689967e-05, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.5892109336399742], "source_area_m2": 0.00016868993843069751, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.3112617525], "source_area_m2": 0.00044634294573884197, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.00022550301743904532, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0012174388796907486, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.9285758725], "source_area_m2": 0.0012175919971882327, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [1, 0.9117307499999999], "source_area_m2": 0.00015048705073873855, "source_faces": 3, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 7.577053640438001e-05, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.00011212934430244976, "source_faces": 3, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 5.6560594128247746e-05, "source_faces": 3, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 0.00022320390936106063, "source_faces": 4, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.00022313903637778134, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "add", "index": 59, "source_area_m2": 0.0006088342779684861, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 60, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 60, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 60, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 60, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 60, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059796529269129, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0009043028700694192, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [1, 0.918873755], "source_area_m2": 0.0003016767828574908, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.28540413750000004], "source_area_m2": 0.0002249199179075967, "source_faces": 1, "view": "+z"}
{"after": 3, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.59760094], "source_area_m2": 0.0006718459631778874, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.5389715475], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.538960925], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.5481204528725461], "source_area_m2": 0.00022625758714311855, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 7.541919571437199e-05, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 5.622997947689967e-05, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.5892109336399742], "source_area_m2": 0.00016868993843069751, "source_faces": 2, "view": "+z"}
{"after": 3, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.3112617525], "source_area_m2": 0.00044634294573884197, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.00022550301743904532, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [1, 0.9117307499999999], "source_area_m2": 0.00015048705073873855, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 7.577053640438001e-05, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.00011212934430244976, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 5.6560594128247746e-05, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.00022320390936106063, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.00022313903637778134, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0003048742971746702, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0006088153657444146, "source_faces": 4, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0006088153657444125, "source_faces": 5, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0006087377946419344, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 6, "decision": "add", "index": 60, "source_area_m2": 7.533136054187076e-05, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [0, -0.090302825], "source_area_m2": 0.0011836060369817378, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 61, "source_area_m2": 0.0008876592563884212, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [0, -0.0766728125], "source_area_m2": 0.0002959467805933179, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [2, 0.548038861821455], "source_area_m2": 0.00022196008544498921, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 61, "source_area_m2": 7.398669514833025e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [0, -0.08348781875], "source_area_m2": 0.00014792230398280037, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 61, "source_area_m2": 7.403778146218885e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 61, "source_area_m2": 7.397392356986492e-05, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 61, "source_area_m2": 7.394838041293545e-05, "source_faces": 4, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.56801433], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658810854831, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.28540413750000004], "source_area_m2": 0.0002249199179075967, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.59760094], "source_area_m2": 0.0006718459631778874, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.5389715475], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.538960925], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 5.622997947689967e-05, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.5892109336399742], "source_area_m2": 0.00016868993843069751, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.3112617525], "source_area_m2": 0.00044634294573884197, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.00022550301743904532, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.00011212934430244976, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 5.6560594128247746e-05, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.00022320390936106063, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.00022313903637778134, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0003048742971746702, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0006088153657444146, "source_faces": 4, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0006088153657444125, "source_faces": 5, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0006087377946419344, "source_faces": 4, "view": "+z"}
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4vy14v`. Separate package, not an alias.
