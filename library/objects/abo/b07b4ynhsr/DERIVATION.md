# ABO B07B4YNHSR: amazon brand – stone & beam tisbury nailhead trim queen bed, cream herringbone

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

61 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 11 → 61 (budget 64). Lost through-rays and signed premature hits: 13 → 13. Baseline covered scan area 19.2012855 of 19.2501592 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 512.88 cm² (1.289%), +z late 475.72 cm² (1.196%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1429, "before": 2595, "decision": "split", "index": 11, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741379015412, "source_faces": 138, "view": "+z"}
{"after": 1538, "before": 2595, "decision": "split", "index": 11, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602279, "source_faces": 117, "view": "+z"}
{"after": 2486, "before": 2595, "decision": "add", "index": 11, "source_area_m2": 0.02040768800906852, "source_faces": 3, "view": "+z"}
{"after": 1320, "before": 2486, "decision": "split", "index": 12, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741379015409, "source_faces": 138, "view": "+z"}
{"after": 1429, "before": 2486, "decision": "split", "index": 12, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602278, "source_faces": 117, "view": "+z"}
{"after": 2416, "before": 2486, "decision": "add", "index": 12, "source_area_m2": 0.013434441510355544, "source_faces": 2, "view": "+z"}
{"after": 1250, "before": 2416, "decision": "split", "index": 13, "plane": [1, -0.31260515999999994], "source_area_m2": 0.1103774137901541, "source_faces": 138, "view": "+z"}
{"after": 1359, "before": 2416, "decision": "split", "index": 13, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602278, "source_faces": 117, "view": "+z"}
{"after": 2309, "before": 2416, "decision": "add", "index": 13, "source_area_m2": 0.01337433250785295, "source_faces": 2, "view": "+z"}
{"after": 1143, "before": 2309, "decision": "split", "index": 14, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741379015409, "source_faces": 138, "view": "+z"}
{"after": 1252, "before": 2309, "decision": "split", "index": 14, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602278, "source_faces": 117, "view": "+z"}
{"after": 2255, "before": 2309, "decision": "add", "index": 14, "source_area_m2": 0.006802560898488296, "source_faces": 2, "view": "+z"}
{"after": 1089, "before": 2255, "decision": "split", "index": 15, "plane": [1, -0.31260515999999994], "source_area_m2": 0.11037741379015409, "source_faces": 138, "view": "+z"}
{"after": 1198, "before": 2255, "decision": "split", "index": 15, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602279, "source_faces": 117, "view": "+z"}
{"after": 2221, "before": 2255, "decision": "add", "index": 15, "source_area_m2": 0.0037777221624580833, "source_faces": 2, "view": "+z"}
{"after": 1055, "before": 2221, "decision": "split", "index": 16, "plane": [1, -0.31260515999999994], "source_area_m2": 0.1103774137901541, "source_faces": 138, "view": "+z"}
{"after": 1164, "before": 2221, "decision": "split", "index": 16, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602279, "source_faces": 117, "view": "+z"}
{"after": 2220, "before": 2221, "decision": "add", "index": 16, "source_area_m2": 0.00018296405906387066, "source_faces": 1, "view": "+z"}
{"after": 1054, "before": 2220, "decision": "split", "index": 17, "plane": [1, -0.31260515999999994], "source_area_m2": 0.1103774137901541, "source_faces": 138, "view": "+z"}
{"after": 1163, "before": 2220, "decision": "split", "index": 17, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602279, "source_faces": 117, "view": "+z"}
{"after": 1385, "before": 2220, "decision": "split", "index": 17, "plane": [1, -0.7052789425], "source_area_m2": 0.06633941783866243, "source_faces": 117, "view": "+z"}
{"after": 1889, "before": 2220, "decision": "add", "index": 17, "source_area_m2": 0.04403799595149166, "source_faces": 35, "view": "+z"}
{"after": 832, "before": 1889, "decision": "split", "index": 18, "plane": [0, 0.1765026], "source_area_m2": 0.08593025265602279, "source_faces": 117, "view": "+z"}
{"after": 1054, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.66955708], "source_area_m2": 0.07090140849353076, "source_faces": 111, "view": "+z"}
{"after": 1609, "before": 1889, "decision": "split", "index": 18, "plane": [0, -0.14246842999999998], "source_area_m2": 0.0342131725653305, "source_faces": 45, "view": "+z"}
{"after": 1112, "before": 1889, "decision": "split", "index": 18, "plane": [0, 0.49547363], "source_area_m2": 0.051717080090692286, "source_faces": 80, "view": "+z"}
{"after": 1401, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760365789645, "source_faces": 83, "view": "+z"}
{"after": 1542, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.4553592575], "source_area_m2": 0.034063804835634315, "source_faces": 40, "view": "+z"}
{"after": 1795, "before": 1889, "decision": "add", "index": 18, "source_area_m2": 0.014721714202733039, "source_faces": 20, "view": "+z"}
{"after": 960, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.66955708], "source_area_m2": 0.07090140849353076, "source_faces": 111, "view": "+z"}
{"after": 847, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.322474255], "source_area_m2": 0.06923734539895883, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1795, "decision": "split", "index": 19, "plane": [0, -0.11638219999999999], "source_area_m2": 0.002316116035810724, "source_faces": 2, "view": "+z"}
{"after": 1307, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760365789645, "source_faces": 83, "view": "+z"}
{"after": 1448, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.4553592575], "source_area_m2": 0.03406380483563431, "source_faces": 40, "view": "+z"}
{"after": 1488, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.0764890525], "source_area_m2": 0.029315518249250935, "source_faces": 41, "view": "+z"}
{"after": 1154, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.5684594575], "source_area_m2": 0.0399218271497079, "source_faces": 73, "view": "+z"}
{"after": 1788, "before": 1795, "decision": "add", "index": 19, "source_area_m2": 0.0011830441800684225, "source_faces": 3, "view": "+z"}
{"after": 953, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.66955708], "source_area_m2": 0.07090140849353076, "source_faces": 111, "view": "+z"}
{"after": 840, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.322474255], "source_area_m2": 0.06923734539895884, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1788, "decision": "split", "index": 20, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 1300, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760365789645, "source_faces": 83, "view": "+z"}
{"after": 1441, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.4553592575], "source_area_m2": 0.03406380483563431, "source_faces": 40, "view": "+z"}
{"after": 1481, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.0764890525], "source_area_m2": 0.029315518249250935, "source_faces": 41, "view": "+z"}
{"after": 1147, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.5684594575], "source_area_m2": 0.0399218271497079, "source_faces": 73, "view": "+z"}
{"after": 1782, "before": 1788, "decision": "add", "index": 20, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 947, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.66955708], "source_area_m2": 0.07090140849353076, "source_faces": 111, "view": "+z"}
{"after": 834, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.322474255], "source_area_m2": 0.06923734539895884, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1782, "decision": "split", "index": 21, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 1294, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.8837549025], "source_area_m2": 0.03683760365789645, "source_faces": 83, "view": "+z"}
{"after": 1435, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.4553592575], "source_area_m2": 0.03406380483563431, "source_faces": 40, "view": "+z"}
{"after": 1475, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.0764890525], "source_area_m2": 0.029315518249250935, "source_faces": 41, "view": "+z"}
{"after": 1141, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.5684594575], "source_area_m2": 0.0399218271497079, "source_faces": 73, "view": "+z"}
{"after": 1782, "before": 1782, "decision": "no_gain", "index": 21, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 1780, "before": 1782, "decision": "split", "index": 21, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 1534, "before": 1782, "decision": "add", "index": 21, "source_area_m2": 0.018216084783181687, "source_faces": 55, "view": "+z"}
{"after": 589, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.322474255], "source_area_m2": 0.06923734539895884, "source_faces": 98, "view": "+z"}
{"after": 947, "before": 1534, "decision": "split", "index": 22, "plane": [1, -0.5620489000000001], "source_area_m2": 0.052625556146346196, "source_faces": 60, "view": "+z"}
{"after": 1532, "before": 1534, "decision": "split", "index": 22, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 1227, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.0764890525], "source_area_m2": 0.029315518249250935, "source_faces": 41, "view": "+z"}
{"after": 896, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.5684594575], "source_area_m2": 0.03992182714970789, "source_faces": 73, "view": "+z"}
{"after": 1184, "before": 1534, "decision": "add", "index": 22, "source_area_m2": 0.026102920316014265, "source_faces": 44, "view": "+z"}
{"after": 239, "before": 1184, "decision": "split", "index": 23, "plane": [0, 0.322474255], "source_area_m2": 0.06923734539895883, "source_faces": 98, "view": "+z"}
{"after": 947, "before": 1184, "decision": "add", "index": 23, "source_area_m2": 0.02804347892982995, "source_faces": 25, "view": "+z"}
{"after": 2, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.322474255], "source_area_m2": 0.06923734539895884, "source_faces": 98, "view": "+z"}
{"after": 945, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 640, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.0764890525], "source_area_m2": 0.029315518249250935, "source_faces": 41, "view": "+z"}
{"after": 309, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.5684594575], "source_area_m2": 0.0399218271497079, "source_faces": 73, "view": "+z"}
{"after": 947, "before": 947, "decision": "no_gain", "index": 24, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 945, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 851, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.046503548749999984], "source_area_m2": 0.011644143333763825, "source_faces": 18, "view": "+z"}
{"after": 736, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.19948165375], "source_area_m2": 0.017671374915487113, "source_faces": 31, "view": "+z"}
{"after": 658, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.44546685625], "source_area_m2": 0.019472464578445665, "source_faces": 46, "view": "+z"}
{"after": 598, "before": 947, "decision": "add", "index": 24, "source_area_m2": 0.020449362571262234, "source_faces": 39, "view": "+z"}
{"after": 2, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.207773435], "source_area_m2": 0.04999939491538047, "source_faces": 68, "view": "+z"}
{"after": 596, "before": 598, "decision": "split", "index": 25, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 403, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.019138642500000014], "source_area_m2": 0.019347473046426616, "source_faces": 26, "view": "+z"}
{"after": 197, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.3964082275], "source_area_m2": 0.030651921868953852, "source_faces": 50, "view": "+z"}
{"after": 598, "before": 598, "decision": "no_gain", "index": 25, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 596, "before": 598, "decision": "split", "index": 25, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 534, "before": 598, "decision": "add", "index": 25, "source_area_m2": 0.008255845067395514, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.28919885500000003], "source_area_m2": 0.04217464609409868, "source_faces": 59, "view": "+z"}
{"after": 532, "before": 534, "decision": "split", "index": 26, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 331, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.1412767725], "source_area_m2": 0.017584834276091806, "source_faces": 32, "view": "+z"}
{"after": 205, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.43712093750000003], "source_area_m2": 0.02458981181800688, "source_faces": 43, "view": "+z"}
{"after": 534, "before": 534, "decision": "no_gain", "index": 26, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 532, "before": 534, "decision": "split", "index": 26, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 454, "before": 534, "decision": "add", "index": 26, "source_area_m2": 0.007632789096635708, "source_faces": 13, "view": "+z"}
{"after": 2, "before": 454, "decision": "split", "index": 27, "plane": [0, 0.348796795], "source_area_m2": 0.035285027292462856, "source_faces": 51, "view": "+z"}
{"after": 452, "before": 454, "decision": "split", "index": 27, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 261, "before": 454, "decision": "split", "index": 27, "plane": [0, 0.2306736825], "source_area_m2": 0.01746517130357641, "source_faces": 31, "view": "+z"}
{"after": 195, "before": 454, "decision": "add", "index": 27, "source_area_m2": 0.017819855988886454, "source_faces": 34, "view": "+z"}
{"after": 2, "before": 195, "decision": "split", "index": 28, "plane": [0, 0.24458424], "source_area_m2": 0.01858210016042762, "source_faces": 25, "view": "+z"}
{"after": 193, "before": 195, "decision": "split", "index": 28, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 116, "before": 195, "decision": "add", "index": 28, "source_area_m2": 0.006861962706964944, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 116, "decision": "split", "index": 29, "plane": [0, 0.29896800500000004], "source_area_m2": 0.013158180317204123, "source_faces": 18, "view": "+z"}
{"after": 114, "before": 116, "decision": "split", "index": 29, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 60, "before": 116, "decision": "add", "index": 29, "source_area_m2": 0.006417695253523746, "source_faces": 17, "view": "+z"}
{"after": 12, "before": 60, "decision": "add", "index": 30, "source_area_m2": 0.005443569428240363, "source_faces": 9, "view": "+z"}
{"after": 2, "before": 12, "decision": "add", "index": 31, "source_area_m2": 0.003344130993272052, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 32, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 32, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 1865, "before": 2407, "decision": "add", "index": 32, "source_area_m2": 0.29579536637663556, "source_faces": 93, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 33, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 33, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 33, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 33, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 33, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 844, "before": 1865, "decision": "split", "index": 33, "plane": [1, 0.47889505500000007], "source_area_m2": 0.0980945699149513, "source_faces": 141, "view": "+z"}
{"after": 1810, "before": 1865, "decision": "split", "index": 33, "plane": [2, 1.073097675], "source_area_m2": 0.07743216487820495, "source_faces": 23, "view": "+z"}
{"after": 1101, "before": 1865, "decision": "split", "index": 33, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807083, "source_faces": 99, "view": "+z"}
{"after": 1845, "before": 1865, "decision": "add", "index": 33, "source_area_m2": 0.04457531408905012, "source_faces": 10, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 34, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 34, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 34, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 34, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 34, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 824, "before": 1845, "decision": "split", "index": 34, "plane": [1, 0.47889505500000007], "source_area_m2": 0.0980945699149513, "source_faces": 141, "view": "+z"}
{"after": 1790, "before": 1845, "decision": "split", "index": 34, "plane": [2, 1.073097675], "source_area_m2": 0.07743216487820498, "source_faces": 23, "view": "+z"}
{"after": 1081, "before": 1845, "decision": "split", "index": 34, "plane": [0, 0.49983831], "source_area_m2": 0.05434252080708299, "source_faces": 99, "view": "+z"}
{"after": 1844, "before": 1845, "decision": "split", "index": 34, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1844, "before": 1845, "decision": "split", "index": 34, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1839, "before": 1845, "decision": "split", "index": 34, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1844, "before": 1845, "decision": "add", "index": 34, "source_area_m2": 2.097539540284101e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 35, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 35, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 35, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 35, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 35, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 824, "before": 1844, "decision": "split", "index": 35, "plane": [1, 0.47889505500000007], "source_area_m2": 0.09809456991495129, "source_faces": 141, "view": "+z"}
{"after": 1789, "before": 1844, "decision": "split", "index": 35, "plane": [2, 1.073097675], "source_area_m2": 0.07743216487820496, "source_faces": 23, "view": "+z"}
{"after": 1080, "before": 1844, "decision": "split", "index": 35, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807082996, "source_faces": 99, "view": "+z"}
{"after": 1843, "before": 1844, "decision": "split", "index": 35, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1843, "before": 1844, "decision": "split", "index": 35, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1838, "before": 1844, "decision": "split", "index": 35, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1618, "before": 1844, "decision": "add", "index": 35, "source_area_m2": 0.02741339952080767, "source_faces": 28, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 36, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 36, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 36, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 36, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 36, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 1563, "before": 1618, "decision": "split", "index": 36, "plane": [2, 1.073097675], "source_area_m2": 0.07743216487820495, "source_faces": 23, "view": "+z"}
{"after": 827, "before": 1618, "decision": "split", "index": 36, "plane": [0, -0.527391615], "source_area_m2": 0.07103758313918179, "source_faces": 120, "view": "+z"}
{"after": 854, "before": 1618, "decision": "split", "index": 36, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807082996, "source_faces": 99, "view": "+z"}
{"after": 1617, "before": 1618, "decision": "split", "index": 36, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1617, "before": 1618, "decision": "split", "index": 36, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1612, "before": 1618, "decision": "split", "index": 36, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1600, "before": 1618, "decision": "add", "index": 36, "source_area_m2": 0.03025837602123329, "source_faces": 10, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 37, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 37, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 37, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 37, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 37, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 809, "before": 1600, "decision": "split", "index": 37, "plane": [0, -0.527391615], "source_area_m2": 0.07103758313918179, "source_faces": 120, "view": "+z"}
{"after": 836, "before": 1600, "decision": "split", "index": 37, "plane": [0, 0.49983831], "source_area_m2": 0.05434252080708299, "source_faces": 99, "view": "+z"}
{"after": 1566, "before": 1600, "decision": "add", "index": 37, "source_area_m2": 0.027567808899199655, "source_faces": 13, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 38, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 38, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 38, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 38, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 38, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 775, "before": 1566, "decision": "split", "index": 38, "plane": [0, -0.527391615], "source_area_m2": 0.07103758313918179, "source_faces": 120, "view": "+z"}
{"after": 802, "before": 1566, "decision": "split", "index": 38, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807082996, "source_faces": 99, "view": "+z"}
{"after": 1565, "before": 1566, "decision": "split", "index": 38, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1565, "before": 1566, "decision": "split", "index": 38, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1563, "before": 1566, "decision": "add", "index": 38, "source_area_m2": 0.004790583804889267, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 39, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 39, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 772, "before": 1563, "decision": "split", "index": 39, "plane": [0, -0.527391615], "source_area_m2": 0.07103758313918179, "source_faces": 120, "view": "+z"}
{"after": 799, "before": 1563, "decision": "split", "index": 39, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807083, "source_faces": 99, "view": "+z"}
{"after": 1562, "before": 1563, "decision": "split", "index": 39, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1562, "before": 1563, "decision": "split", "index": 39, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1557, "before": 1563, "decision": "split", "index": 39, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 876, "before": 1563, "decision": "split", "index": 39, "plane": [1, 0.74240449], "source_area_m2": 0.06033349510030727, "source_faces": 110, "view": "+z"}
{"after": 1456, "before": 1563, "decision": "add", "index": 39, "source_area_m2": 0.010704088038874508, "source_faces": 16, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 40, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 40, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 40, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 40, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 40, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 769, "before": 1456, "decision": "split", "index": 40, "plane": [1, 0.74240449], "source_area_m2": 0.05951924504449802, "source_faces": 106, "view": "+z"}
{"after": 692, "before": 1456, "decision": "split", "index": 40, "plane": [0, 0.49983831], "source_area_m2": 0.05434252080708299, "source_faces": 99, "view": "+z"}
{"after": 1455, "before": 1456, "decision": "split", "index": 40, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1455, "before": 1456, "decision": "split", "index": 40, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1450, "before": 1456, "decision": "split", "index": 40, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1448, "before": 1456, "decision": "add", "index": 40, "source_area_m2": 0.000597823653380635, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 41, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 41, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 41, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 41, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 41, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 769, "before": 1448, "decision": "split", "index": 41, "plane": [1, 0.74240449], "source_area_m2": 0.05951924504449803, "source_faces": 106, "view": "+z"}
{"after": 684, "before": 1448, "decision": "split", "index": 41, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807083, "source_faces": 99, "view": "+z"}
{"after": 1447, "before": 1448, "decision": "split", "index": 41, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1447, "before": 1448, "decision": "split", "index": 41, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1442, "before": 1448, "decision": "split", "index": 41, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1250, "before": 1448, "decision": "add", "index": 41, "source_area_m2": 0.018161814330547955, "source_faces": 20, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 42, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 42, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 42, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 42, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 42, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 486, "before": 1250, "decision": "split", "index": 42, "plane": [0, 0.49983831], "source_area_m2": 0.054342520807083, "source_faces": 99, "view": "+z"}
{"after": 772, "before": 1250, "decision": "split", "index": 42, "plane": [1, 0.84007883], "source_area_m2": 0.043269139037039495, "source_faces": 92, "view": "+z"}
{"after": 1249, "before": 1250, "decision": "split", "index": 42, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 1249, "before": 1250, "decision": "split", "index": 42, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1244, "before": 1250, "decision": "split", "index": 42, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 1035, "before": 1250, "decision": "split", "index": 42, "plane": [0, 0.33297732], "source_area_m2": 0.02014276579715241, "source_faces": 32, "view": "+z"}
{"after": 705, "before": 1250, "decision": "add", "index": 42, "source_area_m2": 0.034199755009930596, "source_faces": 79, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 43, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 43, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 43, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 43, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 43, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 227, "before": 705, "decision": "split", "index": 43, "plane": [1, 0.84007883], "source_area_m2": 0.043269139037039495, "source_faces": 92, "view": "+z"}
{"after": 490, "before": 705, "decision": "split", "index": 43, "plane": [0, 0.34465102999999997], "source_area_m2": 0.021271507517149353, "source_faces": 28, "view": "+z"}
{"after": 704, "before": 705, "decision": "split", "index": 43, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 704, "before": 705, "decision": "split", "index": 43, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 700, "before": 705, "decision": "split", "index": 43, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 699, "before": 705, "decision": "split", "index": 43, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 620, "before": 705, "decision": "add", "index": 43, "source_area_m2": 0.008670815292734335, "source_faces": 18, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 44, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 44, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 44, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 44, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 44, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 250, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.6733504199999999], "source_area_m2": 0.0362914911692352, "source_faces": 83, "view": "+z"}
{"after": 405, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.34465102999999997], "source_area_m2": 0.021271507517149353, "source_faces": 28, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 614, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 318, "before": 620, "decision": "split", "index": 44, "plane": [1, 0.911114455], "source_area_m2": 0.025017918944297366, "source_faces": 73, "view": "+z"}
{"after": 529, "before": 620, "decision": "split", "index": 44, "plane": [0, -0.5923624449999999], "source_area_m2": 0.011273572224937828, "source_faces": 18, "view": "+z"}
{"after": 554, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.25538368], "source_area_m2": 0.008436972484017723, "source_faces": 16, "view": "+z"}
{"after": 471, "before": 620, "decision": "split", "index": 44, "plane": [0, 0.43391838], "source_area_m2": 0.012834535033131629, "source_faces": 24, "view": "+z"}
{"after": 620, "before": 620, "decision": "no_gain", "index": 44, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 619, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 620, "before": 620, "decision": "no_gain", "index": 44, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 620, "before": 620, "decision": "no_gain", "index": 44, "source_area_m2": 0.0003956104723135994, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.5583175], "source_area_m2": 0.0011808903207310417, "source_faces": 2, "view": "+z"}
{"after": 618, "before": 620, "decision": "split", "index": 44, "plane": [2, 0.5581722849999999], "source_area_m2": 0.0007140037990653741, "source_faces": 2, "view": "+z"}
{"after": 616, "before": 620, "decision": "add", "index": 44, "source_area_m2": 0.0002395134033355695, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 45, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 45, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 45, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 45, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 45, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 250, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.6733504199999999], "source_area_m2": 0.0362914911692352, "source_faces": 83, "view": "+z"}
{"after": 401, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.34465102999999997], "source_area_m2": 0.021271507517149353, "source_faces": 28, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 611, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 614, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 318, "before": 616, "decision": "split", "index": 45, "plane": [1, 0.911114455], "source_area_m2": 0.025017918944297366, "source_faces": 73, "view": "+z"}
{"after": 525, "before": 616, "decision": "split", "index": 45, "plane": [0, -0.5923624449999999], "source_area_m2": 0.011273572224937828, "source_faces": 18, "view": "+z"}
{"after": 550, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.25538368], "source_area_m2": 0.008436972484017723, "source_faces": 16, "view": "+z"}
{"after": 467, "before": 616, "decision": "split", "index": 45, "plane": [0, 0.43391838], "source_area_m2": 0.012834535033131629, "source_faces": 24, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 615, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.0003956104723135994, "source_faces": 1, "view": "+z"}
{"after": 611, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.5583175], "source_area_m2": 0.0011808903207310417, "source_faces": 2, "view": "+z"}
{"after": 614, "before": 616, "decision": "split", "index": 45, "plane": [2, 0.5581722849999999], "source_area_m2": 0.0007140037990653741, "source_faces": 2, "view": "+z"}
{"after": 616, "before": 616, "decision": "no_gain", "index": 45, "source_area_m2": 0.0002395134033355695, "source_faces": 1, "view": "+z"}
{"after": 544, "before": 616, "decision": "add", "index": 45, "source_area_m2": 0.008122187983209201, "source_faces": 19, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 46, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 46, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 46, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 46, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 46, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 223, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.672862945], "source_area_m2": 0.029435920473542227, "source_faces": 74, "view": "+z"}
{"after": 329, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.34465102999999997], "source_area_m2": 0.021271507517149353, "source_faces": 28, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 539, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 542, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.76299372], "source_area_m2": 0.000953517202400943, "source_faces": 1, "view": "+z"}
{"after": 314, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.7536071825], "source_area_m2": 0.018190991744198675, "source_faces": 64, "view": "+z"}
{"after": 453, "before": 544, "decision": "split", "index": 46, "plane": [0, -0.5921187075], "source_area_m2": 0.01124492872934355, "source_faces": 18, "view": "+z"}
{"after": 478, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.25538368], "source_area_m2": 0.008436972484017723, "source_faces": 16, "view": "+z"}
{"after": 395, "before": 544, "decision": "split", "index": 46, "plane": [0, 0.43391838], "source_area_m2": 0.012834535033131629, "source_faces": 24, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0003956104723135994, "source_faces": 1, "view": "+z"}
{"after": 539, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.5583175], "source_area_m2": 0.0011808903207310417, "source_faces": 2, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 543, "before": 544, "decision": "split", "index": 46, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 542, "before": 544, "decision": "split", "index": 46, "plane": [2, 0.5581722849999999], "source_area_m2": 0.0007140037990653741, "source_faces": 2, "view": "+z"}
{"after": 544, "before": 544, "decision": "no_gain", "index": 46, "source_area_m2": 0.0002395134033355695, "source_faces": 1, "view": "+z"}
{"after": 373, "before": 544, "decision": "add", "index": 46, "source_area_m2": 0.013188943893766899, "source_faces": 61, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 47, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 47, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 47, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 47, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 47, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 158, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.34465102999999997], "source_area_m2": 0.02127150751714935, "source_faces": 28, "view": "+z"}
{"after": 223, "before": 373, "decision": "split", "index": 47, "plane": [0, -0.64781561], "source_area_m2": 0.01697769590100707, "source_faces": 19, "view": "+z"}
{"after": 372, "before": 373, "decision": "split", "index": 47, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 372, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 368, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 372, "before": 373, "decision": "split", "index": 47, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 307, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.25538368], "source_area_m2": 0.008436972484017723, "source_faces": 16, "view": "+z"}
{"after": 224, "before": 373, "decision": "split", "index": 47, "plane": [0, 0.43391838], "source_area_m2": 0.012834535033131629, "source_faces": 24, "view": "+z"}
{"after": 296, "before": 373, "decision": "add", "index": 47, "source_area_m2": 0.007705277525593566, "source_faces": 16, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 48, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 48, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 48, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 48, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 48, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 81, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.34465102999999997], "source_area_m2": 0.02127150751714935, "source_faces": 28, "view": "+z"}
{"after": 223, "before": 296, "decision": "split", "index": 48, "plane": [0, -0.5854297549999999], "source_area_m2": 0.01043218240056177, "source_faces": 12, "view": "+z"}
{"after": 295, "before": 296, "decision": "split", "index": 48, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 295, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 291, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 295, "before": 296, "decision": "split", "index": 48, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 230, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.25538368], "source_area_m2": 0.008436972484017723, "source_faces": 16, "view": "+z"}
{"after": 147, "before": 296, "decision": "split", "index": 48, "plane": [0, 0.43391838], "source_area_m2": 0.01283453503313163, "source_faces": 24, "view": "+z"}
{"after": 243, "before": 296, "decision": "add", "index": 48, "source_area_m2": 0.007431226689322724, "source_faces": 14, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 49, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 49, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 49, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 49, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 49, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 28, "before": 243, "decision": "split", "index": 49, "plane": [0, 0.34465102999999997], "source_area_m2": 0.021271507517149346, "source_faces": 28, "view": "+z"}
{"after": 242, "before": 243, "decision": "split", "index": 49, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 242, "before": 243, "decision": "split", "index": 49, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 223, "before": 243, "decision": "add", "index": 49, "source_area_m2": 0.0030114330642218453, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 50, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 50, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 50, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 50, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 50, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 8, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.34465102999999997], "source_area_m2": 0.021271507517149353, "source_faces": 28, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 218, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 157, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.25538368], "source_area_m2": 0.008436972484017723, "source_faces": 16, "view": "+z"}
{"after": 74, "before": 223, "decision": "split", "index": 50, "plane": [0, 0.43391838], "source_area_m2": 0.01283453503313163, "source_faces": 24, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.0003956104723135994, "source_faces": 1, "view": "+z"}
{"after": 218, "before": 223, "decision": "split", "index": 50, "plane": [2, 0.5583175], "source_area_m2": 0.0011808903207310417, "source_faces": 2, "view": "+z"}
{"after": 223, "before": 223, "decision": "no_gain", "index": 50, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 222, "before": 223, "decision": "split", "index": 50, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 213, "before": 223, "decision": "add", "index": 50, "source_area_m2": 0.002164697564380826, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 51, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 51, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 51, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 51, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 51, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 8, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.371497625], "source_area_m2": 0.01943038511614288, "source_faces": 26, "view": "+z"}
{"after": 212, "before": 213, "decision": "split", "index": 51, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 212, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 208, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 212, "before": 213, "decision": "split", "index": 51, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 133, "before": 213, "decision": "split", "index": 51, "plane": [0, 0.2956535725], "source_area_m2": 0.009368670171712756, "source_faces": 14, "view": "+z"}
{"after": 88, "before": 213, "decision": "add", "index": 51, "source_area_m2": 0.010061714944430127, "source_faces": 24, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 52, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 52, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 52, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 52, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 52, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 8, "before": 88, "decision": "split", "index": 52, "plane": [0, 0.29761060500000003], "source_area_m2": 0.009743536946815253, "source_faces": 11, "view": "+z"}
{"after": 87, "before": 88, "decision": "split", "index": 52, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 87, "before": 88, "decision": "split", "index": 52, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 83, "before": 88, "decision": "split", "index": 52, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 87, "before": 88, "decision": "split", "index": 52, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 69, "before": 88, "decision": "add", "index": 52, "source_area_m2": 0.0022048187164079003, "source_faces": 6, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 53, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 53, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 53, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 53, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 53, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 8, "before": 69, "decision": "split", "index": 53, "plane": [0, 0.32386795], "source_area_m2": 0.007932612267365162, "source_faces": 9, "view": "+z"}
{"after": 68, "before": 69, "decision": "split", "index": 53, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 68, "before": 69, "decision": "split", "index": 53, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 64, "before": 69, "decision": "split", "index": 53, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 68, "before": 69, "decision": "split", "index": 53, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 48, "before": 69, "decision": "split", "index": 53, "plane": [2, 0.5871072814025864], "source_area_m2": 0.0026384263080052378, "source_faces": 3, "view": "+z"}
{"after": 29, "before": 69, "decision": "add", "index": 53, "source_area_m2": 0.005294185959359921, "source_faces": 12, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 54, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 54, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 54, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 54, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 54, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 28, "before": 29, "decision": "split", "index": 54, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 28, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 24, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 28, "before": 29, "decision": "split", "index": 54, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.29863828500000006], "source_area_m2": 0.001135389155115308, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 29, "decision": "split", "index": 54, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 29, "decision": "add", "index": 54, "source_area_m2": 0.0006388960940435806, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 55, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 55, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 55, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 55, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 55, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 17, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.29863828500000006], "source_area_m2": 0.001135389155115308, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.0003956104723135994, "source_faces": 1, "view": "+z"}
{"after": 17, "before": 22, "decision": "split", "index": 55, "plane": [2, 0.5583175], "source_area_m2": 0.0011808903207310417, "source_faces": 2, "view": "+z"}
{"after": 22, "before": 22, "decision": "no_gain", "index": 55, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 21, "before": 22, "decision": "split", "index": 55, "plane": [0, 0.2857105575], "source_area_m2": 0.0002855212942447752, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 22, "decision": "add", "index": 55, "source_area_m2": 0.0008498678608705324, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 56, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 56, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 56, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 56, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 56, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.7265472700000001], "source_area_m2": 0.0015765007930446393, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.29863828500000006], "source_area_m2": 0.001135389155115308, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0003956104723135994, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.5583175], "source_area_m2": 0.0011808903207310417, "source_faces": 2, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.2857105575], "source_area_m2": 0.0002855212942447752, "source_faces": 1, "view": "+z"}
{"after": 16, "before": 16, "decision": "no_gain", "index": 56, "source_area_m2": 0.0008498678608705324, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.2854041375], "source_area_m2": 0.00022491978679719876, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 16, "decision": "split", "index": 56, "plane": [2, 0.59760094], "source_area_m2": 0.0006718460934489909, "source_faces": 2, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, -0.53899793], "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, -0.53898729], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.5389715775000001], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 15, "before": 16, "decision": "split", "index": 56, "plane": [0, 0.5389609550000002], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"before": 16, "decision": "degenerate", "index": 56, "source_area_m2": 0.0007867628384478442, "source_faces": 3, "view": "+z"}
{"after": 11, "before": 16, "decision": "add", "index": 56, "source_area_m2": 0.00039412748228319675, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 57, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 57, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 57, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 57, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 57, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.29863828500000006], "source_area_m2": 0.001135389155115308, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.2857105575], "source_area_m2": 0.0002855212942447752, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 0.0008498678608705324, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.2854041375], "source_area_m2": 0.00022491978679719876, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.59760094], "source_area_m2": 0.0006718460934489909, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, -0.53899793], "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, -0.53898729], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.5389715775000001], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [0, 0.5389609550000002], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 11, "decision": "split", "index": 57, "plane": [2, 0.5481204528725461], "source_area_m2": 0.0002262575642146789, "source_faces": 2, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 7.541918807155879e-05, "source_faces": 1, "view": "+z"}
{"after": 11, "before": 11, "decision": "no_gain", "index": 57, "source_area_m2": 7.13803235611932e-05, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 11, "decision": "add", "index": 57, "source_area_m2": 0.00021414097068358148, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 58, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 58, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 58, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 58, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 58, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 3, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.2854041375], "source_area_m2": 0.00022491978679719876, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.59760094], "source_area_m2": 0.0006718460934489909, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, -0.53899793], "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, -0.53898729], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.5389715775000001], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.5389609550000002], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.5481204528725461], "source_area_m2": 0.0002262575642146789, "source_faces": 2, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 7.541918807155879e-05, "source_faces": 1, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 5.622994669929933e-05, "source_faces": 1, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.5892109286958542], "source_area_m2": 0.0001686898400978992, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.31126175250000004], "source_area_m2": 0.00044634307384970373, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.00022550301959928706, "source_faces": 3, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 0.0003058172370736034, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.8867421175000001], "source_area_m2": 0.0009137176604067042, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0012174388796907423, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.9285758725], "source_area_m2": 0.0012175919971882357, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"before": 10, "decision": "degenerate", "index": 58, "source_area_m2": 0.00015048703548871622, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [1, 0.9117307499999999], "source_area_m2": 7.577052872596274e-05, "source_faces": 3, "view": "+z"}
{"after": 10, "before": 10, "decision": "no_gain", "index": 58, "source_area_m2": 0.0001121292787486911, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 10, "decision": "split", "index": 58, "plane": [0, 0.29186854125], "source_area_m2": 5.656056134920811e-05, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 10, "decision": "split", "index": 58, "plane": [2, 0.5891080525], "source_area_m2": 0.00022320390838838372, "source_faces": 4, "view": "+z"}
{"after": 7, "before": 10, "decision": "add", "index": 58, "source_area_m2": 0.00022313916546132007, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 59, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 59, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 59, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 59, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 59, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, -0.56804165], "source_area_m2": 0.004873349473675053, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 3, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.001218783699315771, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.907658995], "source_area_m2": 0.003654565774359286, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.2854041375], "source_area_m2": 0.00022491978679719876, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.59760094], "source_area_m2": 0.0006718460934489909, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, -0.53899793], "source_area_m2": 0.0012195348974803066, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, -0.53898729], "source_area_m2": 0.0024350308768789795, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.5389715775000001], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.5389609550000002], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.5481204528725461], "source_area_m2": 0.0002262575642146789, "source_faces": 2, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 7.541918807155879e-05, "source_faces": 1, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 5.622994669929933e-05, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.5892109286958542], "source_area_m2": 0.0001686898400978992, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.31126175250000004], "source_area_m2": 0.00044634307384970373, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.00022550301959928706, "source_faces": 3, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 0.0003058172370736034, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.8867421175000001], "source_area_m2": 0.0009137176604067042, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0012174388796907423, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.9285758725], "source_area_m2": 0.0012175919971882357, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 0.00015048703548871622, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [1, 0.9117307499999999], "source_area_m2": 7.577052872596274e-05, "source_faces": 3, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.0001121292787486911, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, 0.29186854125], "source_area_m2": 5.656056134920811e-05, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 7, "decision": "split", "index": 59, "plane": [2, 0.5891080525], "source_area_m2": 0.00022320390838838372, "source_faces": 4, "view": "+z"}
{"after": 7, "before": 7, "decision": "no_gain", "index": 59, "source_area_m2": 0.00022313916546132007, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 7, "decision": "split", "index": 59, "plane": [0, -0.5244813899999999], "source_area_m2": 0.00030488338243821715, "source_faces": 4, "view": "+z"}
{"before": 7, "decision": "degenerate", "index": 59, "source_area_m2": 0.0006088342779684884, "source_faces": 5, "view": "+z"}
{"after": 6, "before": 7, "decision": "add", "index": 59, "source_area_m2": 0.0006088342779684884, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 60, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 60, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 60, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 60, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 60, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [1, 0.9045877449999999], "source_area_m2": 0.0012059795307156227, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0009043027784293819, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [1, 0.918873755], "source_area_m2": 0.00030167675228623793, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.2854041375], "source_area_m2": 0.00022491978679719876, "source_faces": 1, "view": "+z"}
{"after": 3, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.59760094], "source_area_m2": 0.0006718460934489909, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.5389715775000001], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.5389609550000002], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.5481204528725461], "source_area_m2": 0.0002262575642146789, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 7.541918807155879e-05, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 5.622994669929933e-05, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.5892109286958542], "source_area_m2": 0.0001686898400978992, "source_faces": 2, "view": "+z"}
{"after": 3, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.31126175250000004], "source_area_m2": 0.00044634307384970373, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.00022550301959928706, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.00015048703548871622, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [1, 0.9117307499999999], "source_area_m2": 7.577052872596274e-05, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.0001121292787486911, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 60, "plane": [0, 0.29186854125], "source_area_m2": 5.656056134920811e-05, "source_faces": 3, "view": "+z"}
{"after": 3, "before": 6, "decision": "split", "index": 60, "plane": [2, 0.5891080525], "source_area_m2": 0.00022320390838838372, "source_faces": 4, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 60, "source_area_m2": 0.00022313916546132007, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0003048742971746702, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0006088153657444146, "source_faces": 4, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0006088153657444125, "source_faces": 5, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 60, "source_area_m2": 0.0006087377946419344, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 6, "decision": "add", "index": 60, "source_area_m2": 5.665222621727012e-05, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [0, -0.09030281999999999], "source_area_m2": 0.0011836058199035245, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 61, "source_area_m2": 0.0008876590935797584, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [0, -0.07667281], "source_area_m2": 0.0002959467263237658, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 61, "plane": [2, 0.5480388618217593], "source_area_m2": 0.0002219600447428247, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 61, "source_area_m2": 7.398668158094181e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 61, "source_area_m2": 0.00014792227685739295, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 61, "source_area_m2": 7.403776788543175e-05, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.5680143600000002], "source_area_m2": 0.004873193774425966, "source_faces": 1, "view": "+z"}
{"after": 1, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.298332945], "source_area_m2": 0.0008967658802461898, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.9076591700000001], "source_area_m2": 0.0036544497338723775, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.0012187440405535851, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.2854041375], "source_area_m2": 0.00022491978679719876, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.59760094], "source_area_m2": 0.0006718460934489909, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.5389715775000001], "source_area_m2": 0.0012194985553046487, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.5389609550000002], "source_area_m2": 0.0024349511785677286, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 5.622994669929933e-05, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.5892109286958542], "source_area_m2": 0.0001686898400978992, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.31126175250000004], "source_area_m2": 0.00044634307384970373, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.00022550301959928706, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.88674229], "source_area_m2": 0.0009136896629190859, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0003058088923855624, "source_faces": 4, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.92857605], "source_area_m2": 0.0012175531603863482, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.0012173980181813808, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.0001121292787486911, "source_faces": 3, "view": "+z"}
{"after": 4, "before": 5, "decision": "split", "index": 61, "plane": [0, 0.29186854125], "source_area_m2": 5.656056134920811e-05, "source_faces": 3, "view": "+z"}
{"after": 2, "before": 5, "decision": "split", "index": 61, "plane": [2, 0.5891080525], "source_area_m2": 0.00022320390838838372, "source_faces": 4, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 61, "source_area_m2": 0.00022313916546132007, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0003048742971746702, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0006088153657444146, "source_faces": 4, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0006088153657444125, "source_faces": 5, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.0006087377946419344, "source_faces": 4, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 4.2255113686952154e-05, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.00011143664686923837, "source_faces": 4, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 61, "source_area_m2": 0.00011176726151914534, "source_faces": 6, "view": "+z"}
```

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07b4w2pjg`. The render and geometry use this listing’s own scan.
