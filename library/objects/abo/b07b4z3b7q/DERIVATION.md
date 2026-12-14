# ABO B07B4Z3B7Q: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 10 → 10. Baseline covered scan area 31.7073923 of 31.7073923 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 533.85 cm² (1.126%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1234, "before": 2491, "decision": "split", "index": 48, "plane": [0, 0.3348730800000001], "source_area_m2": 0.15434258371802612, "source_faces": 141, "view": "+z"}
{"after": 1266, "before": 2491, "decision": "split", "index": 48, "plane": [1, 0.2560385749999999], "source_area_m2": 0.1325553221754743, "source_faces": 122, "view": "+z"}
{"after": 2480, "before": 2491, "decision": "split", "index": 48, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 2490, "before": 2491, "decision": "split", "index": 48, "plane": [2, 0.5360612549999997], "source_area_m2": 0.0007160901762919157, "source_faces": 1, "view": "+z"}
{"after": 2063, "before": 2491, "decision": "split", "index": 48, "plane": [0, -0.09391712999999971], "source_area_m2": 0.078275408573819, "source_faces": 42, "view": "+z"}
{"after": 1662, "before": 2491, "decision": "split", "index": 48, "plane": [0, 0.7636632899999998], "source_area_m2": 0.07606717514420713, "source_faces": 111, "view": "+z"}
{"after": 2140, "before": 2491, "decision": "split", "index": 48, "plane": [1, -0.07433827249999993], "source_area_m2": 0.04813191231935107, "source_faces": 44, "view": "+z"}
{"after": 1617, "before": 2491, "decision": "split", "index": 48, "plane": [1, 0.5864154224999997], "source_area_m2": 0.08442340985612325, "source_faces": 88, "view": "+z"}
{"after": 2487, "before": 2491, "decision": "add", "index": 48, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 1230, "before": 2487, "decision": "split", "index": 49, "plane": [0, 0.3348730800000001], "source_area_m2": 0.15434258371802612, "source_faces": 141, "view": "+z"}
{"after": 1262, "before": 2487, "decision": "split", "index": 49, "plane": [1, 0.2560385749999999], "source_area_m2": 0.1325553221754743, "source_faces": 122, "view": "+z"}
{"after": 2480, "before": 2487, "decision": "split", "index": 49, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 2486, "before": 2487, "decision": "split", "index": 49, "plane": [2, 0.5360612549999997], "source_area_m2": 0.0007160901762919157, "source_faces": 1, "view": "+z"}
{"after": 2059, "before": 2487, "decision": "split", "index": 49, "plane": [0, -0.09391712999999971], "source_area_m2": 0.078275408573819, "source_faces": 42, "view": "+z"}
{"after": 1658, "before": 2487, "decision": "split", "index": 49, "plane": [0, 0.7636632899999998], "source_area_m2": 0.07606717514420713, "source_faces": 111, "view": "+z"}
{"after": 2136, "before": 2487, "decision": "split", "index": 49, "plane": [1, -0.07433827249999993], "source_area_m2": 0.04813191231935107, "source_faces": 44, "view": "+z"}
{"after": 1613, "before": 2487, "decision": "split", "index": 49, "plane": [1, 0.5864154224999997], "source_area_m2": 0.08442340985612325, "source_faces": 88, "view": "+z"}
{"after": 2487, "before": 2487, "decision": "no_gain", "index": 49, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 2480, "before": 2487, "decision": "split", "index": 49, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 2486, "before": 2487, "decision": "split", "index": 49, "plane": [2, 0.5202000874999996], "source_area_m2": 0.0005355169054738003, "source_faces": 2, "view": "+z"}
{"after": 2486, "before": 2487, "decision": "add", "index": 49, "source_area_m2": 0.00018057327081811666, "source_faces": 1, "view": "+z"}
{"after": 1229, "before": 2486, "decision": "split", "index": 50, "plane": [0, 0.3348730800000001], "source_area_m2": 0.15434258371802612, "source_faces": 141, "view": "+z"}
{"after": 1261, "before": 2486, "decision": "split", "index": 50, "plane": [1, 0.2560385749999999], "source_area_m2": 0.1325553221754743, "source_faces": 122, "view": "+z"}
{"after": 2479, "before": 2486, "decision": "split", "index": 50, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 2058, "before": 2486, "decision": "split", "index": 50, "plane": [0, -0.09391712999999971], "source_area_m2": 0.078275408573819, "source_faces": 42, "view": "+z"}
{"after": 1657, "before": 2486, "decision": "split", "index": 50, "plane": [0, 0.7636632899999998], "source_area_m2": 0.07606717514420713, "source_faces": 111, "view": "+z"}
{"after": 2135, "before": 2486, "decision": "split", "index": 50, "plane": [1, -0.07433827249999993], "source_area_m2": 0.04813191231935107, "source_faces": 44, "view": "+z"}
{"after": 1612, "before": 2486, "decision": "split", "index": 50, "plane": [1, 0.5864154224999997], "source_area_m2": 0.08442340985612323, "source_faces": 88, "view": "+z"}
{"after": 2486, "before": 2486, "decision": "no_gain", "index": 50, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 2479, "before": 2486, "decision": "split", "index": 50, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 2368, "before": 2486, "decision": "add", "index": 50, "source_area_m2": 0.025924612337690923, "source_faces": 18, "view": "+z"}
{"after": 1143, "before": 2368, "decision": "split", "index": 51, "plane": [1, 0.2560385749999999], "source_area_m2": 0.1325553221754743, "source_faces": 122, "view": "+z"}
{"after": 1229, "before": 2368, "decision": "split", "index": 51, "plane": [0, 0.5209946849999999], "source_area_m2": 0.13096601361392807, "source_faces": 128, "view": "+z"}
{"after": 2361, "before": 2368, "decision": "split", "index": 51, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 2017, "before": 2368, "decision": "split", "index": 51, "plane": [1, -0.07433827249999993], "source_area_m2": 0.04813191231935107, "source_faces": 44, "view": "+z"}
{"after": 1494, "before": 2368, "decision": "split", "index": 51, "plane": [1, 0.5864154224999997], "source_area_m2": 0.08442340985612325, "source_faces": 88, "view": "+z"}
{"after": 1914, "before": 2368, "decision": "split", "index": 51, "plane": [0, 0.18526527750000002], "source_area_m2": 0.07094639304510779, "source_faces": 41, "view": "+z"}
{"after": 1683, "before": 2368, "decision": "split", "index": 51, "plane": [0, 0.8567240924999996], "source_area_m2": 0.06001962056882028, "source_faces": 99, "view": "+z"}
{"after": 2368, "before": 2368, "decision": "no_gain", "index": 51, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 2361, "before": 2368, "decision": "split", "index": 51, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 2253, "before": 2368, "decision": "add", "index": 51, "source_area_m2": 0.01785920454743608, "source_faces": 16, "view": "+z"}
{"after": 1114, "before": 2253, "decision": "split", "index": 52, "plane": [0, 0.5209946849999999], "source_area_m2": 0.13096601361392807, "source_faces": 128, "view": "+z"}
{"after": 1143, "before": 2253, "decision": "split", "index": 52, "plane": [1, 0.39256559999999974], "source_area_m2": 0.11577157431005494, "source_faces": 109, "view": "+z"}
{"after": 2246, "before": 2253, "decision": "split", "index": 52, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 1799, "before": 2253, "decision": "split", "index": 52, "plane": [0, 0.18526527750000002], "source_area_m2": 0.07094639304510779, "source_faces": 41, "view": "+z"}
{"after": 1568, "before": 2253, "decision": "split", "index": 52, "plane": [0, 0.8567240924999996], "source_area_m2": 0.06001962056882028, "source_faces": 99, "view": "+z"}
{"after": 1886, "before": 2253, "decision": "split", "index": 52, "plane": [1, 0.13045226499999985], "source_area_m2": 0.04567345713048661, "source_faces": 47, "view": "+z"}
{"after": 1510, "before": 2253, "decision": "split", "index": 52, "plane": [1, 0.6546789349999995], "source_area_m2": 0.07009811717956833, "source_faces": 78, "view": "+z"}
{"after": 2253, "before": 2253, "decision": "no_gain", "index": 52, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 2246, "before": 2253, "decision": "split", "index": 52, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 2058, "before": 2253, "decision": "split", "index": 52, "plane": [0, 0.01740057375000013], "source_area_m2": 0.03563963252252056, "source_faces": 23, "view": "+z"}
{"after": 1994, "before": 2253, "decision": "split", "index": 52, "plane": [0, 0.35312998124999984], "source_area_m2": 0.03530676052258722, "source_faces": 30, "view": "+z"}
{"after": 1949, "before": 2253, "decision": "add", "index": 52, "source_area_m2": 0.028810435569057487, "source_faces": 43, "view": "+z"}
{"after": 839, "before": 1949, "decision": "split", "index": 53, "plane": [1, 0.39256559999999974], "source_area_m2": 0.11577157431005494, "source_faces": 109, "view": "+z"}
{"after": 1495, "before": 1949, "decision": "split", "index": 53, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570887, "source_faces": 38, "view": "+z"}
{"after": 1568, "before": 1949, "decision": "split", "index": 53, "plane": [0, 1.0182999949999996], "source_area_m2": 0.03229778221676249, "source_faces": 66, "view": "+z"}
{"after": 1942, "before": 1949, "decision": "split", "index": 53, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 1582, "before": 1949, "decision": "split", "index": 53, "plane": [1, 0.13045226499999985], "source_area_m2": 0.04567345713048661, "source_faces": 47, "view": "+z"}
{"after": 1206, "before": 1949, "decision": "split", "index": 53, "plane": [1, 0.6546789349999995], "source_area_m2": 0.07009811717956833, "source_faces": 78, "view": "+z"}
{"after": 1750, "before": 1949, "decision": "split", "index": 53, "plane": [0, 0.021739802500000165], "source_area_m2": 0.036866163422187334, "source_faces": 23, "view": "+z"}
{"after": 1694, "before": 1949, "decision": "split", "index": 53, "plane": [0, 0.3661476675], "source_area_m2": 0.03556924611352154, "source_faces": 27, "view": "+z"}
{"after": 1768, "before": 1949, "decision": "split", "index": 53, "plane": [0, 0.9312232424999993], "source_area_m2": 0.01636262552655641, "source_faces": 35, "view": "+z"}
{"after": 1749, "before": 1949, "decision": "add", "index": 53, "source_area_m2": 0.015935156690206072, "source_faces": 47, "view": "+z"}
{"after": 642, "before": 1749, "decision": "split", "index": 54, "plane": [1, 0.39256559999999974], "source_area_m2": 0.11577157431005494, "source_faces": 109, "view": "+z"}
{"after": 1295, "before": 1749, "decision": "split", "index": 54, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570886, "source_faces": 38, "view": "+z"}
{"after": 1568, "before": 1749, "decision": "split", "index": 54, "plane": [0, 0.9403125649999995], "source_area_m2": 0.017312447053277474, "source_faces": 30, "view": "+z"}
{"after": 1742, "before": 1749, "decision": "split", "index": 54, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 1382, "before": 1749, "decision": "split", "index": 54, "plane": [1, 0.13045226499999985], "source_area_m2": 0.04567345713048661, "source_faces": 47, "view": "+z"}
{"after": 1009, "before": 1749, "decision": "split", "index": 54, "plane": [1, 0.6546789349999995], "source_area_m2": 0.07009811717956833, "source_faces": 78, "view": "+z"}
{"after": 1550, "before": 1749, "decision": "split", "index": 54, "plane": [0, 0.021739802500000165], "source_area_m2": 0.03686616342218734, "source_faces": 23, "view": "+z"}
{"after": 1494, "before": 1749, "decision": "split", "index": 54, "plane": [0, 0.3661476675], "source_area_m2": 0.03556924611352154, "source_faces": 27, "view": "+z"}
{"after": 1658, "before": 1749, "decision": "add", "index": 54, "source_area_m2": 0.008869393470122038, "source_faces": 19, "view": "+z"}
{"after": 551, "before": 1658, "decision": "split", "index": 55, "plane": [1, 0.39256559999999974], "source_area_m2": 0.11577157431005493, "source_faces": 109, "view": "+z"}
{"after": 1204, "before": 1658, "decision": "split", "index": 55, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570886, "source_faces": 38, "view": "+z"}
{"after": 1568, "before": 1658, "decision": "split", "index": 55, "plane": [0, 0.9693799899999995], "source_area_m2": 0.009621986672943006, "source_faces": 19, "view": "+z"}
{"after": 1651, "before": 1658, "decision": "split", "index": 55, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 1291, "before": 1658, "decision": "split", "index": 55, "plane": [1, 0.13045226499999985], "source_area_m2": 0.04567345713048661, "source_faces": 47, "view": "+z"}
{"after": 918, "before": 1658, "decision": "split", "index": 55, "plane": [1, 0.6546789349999995], "source_area_m2": 0.07009811717956835, "source_faces": 78, "view": "+z"}
{"after": 1459, "before": 1658, "decision": "split", "index": 55, "plane": [0, 0.021739802500000165], "source_area_m2": 0.03686616342218734, "source_faces": 23, "view": "+z"}
{"after": 1403, "before": 1658, "decision": "split", "index": 55, "plane": [0, 0.3661476675], "source_area_m2": 0.03556924611352154, "source_faces": 27, "view": "+z"}
{"after": 1628, "before": 1658, "decision": "add", "index": 55, "source_area_m2": 0.003944930882202144, "source_faces": 16, "view": "+z"}
{"after": 521, "before": 1628, "decision": "split", "index": 56, "plane": [1, 0.39256559999999974], "source_area_m2": 0.11577157431005494, "source_faces": 109, "view": "+z"}
{"after": 1174, "before": 1628, "decision": "split", "index": 56, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570887, "source_faces": 38, "view": "+z"}
{"after": 1568, "before": 1628, "decision": "add", "index": 56, "source_area_m2": 0.006985702247355762, "source_faces": 14, "view": "+z"}
{"after": 461, "before": 1568, "decision": "split", "index": 57, "plane": [1, 0.39256559999999974], "source_area_m2": 0.11577157431005494, "source_faces": 109, "view": "+z"}
{"after": 1114, "before": 1568, "decision": "split", "index": 57, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570887, "source_faces": 38, "view": "+z"}
{"after": 1561, "before": 1568, "decision": "split", "index": 57, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 1201, "before": 1568, "decision": "split", "index": 57, "plane": [1, 0.13045226499999985], "source_area_m2": 0.04567345713048661, "source_faces": 47, "view": "+z"}
{"after": 828, "before": 1568, "decision": "split", "index": 57, "plane": [1, 0.6546789349999995], "source_area_m2": 0.07009811717956833, "source_faces": 78, "view": "+z"}
{"after": 1369, "before": 1568, "decision": "split", "index": 57, "plane": [0, 0.021739802500000165], "source_area_m2": 0.036866163422187334, "source_faces": 23, "view": "+z"}
{"after": 1313, "before": 1568, "decision": "split", "index": 57, "plane": [0, 0.3661476675], "source_area_m2": 0.03556924611352154, "source_faces": 27, "view": "+z"}
{"after": 1568, "before": 1568, "decision": "no_gain", "index": 57, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 1561, "before": 1568, "decision": "split", "index": 57, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 1422, "before": 1568, "decision": "split", "index": 57, "plane": [1, -0.0006044025000000313], "source_area_m2": 0.02219509372367228, "source_faces": 22, "view": "+z"}
{"after": 1347, "before": 1568, "decision": "split", "index": 57, "plane": [1, 0.2615089324999997], "source_area_m2": 0.023478363406814324, "source_faces": 33, "view": "+z"}
{"after": 1205, "before": 1568, "decision": "split", "index": 57, "plane": [1, 0.5236222674999994], "source_area_m2": 0.03722644445580023, "source_faces": 53, "view": "+z"}
{"after": 1191, "before": 1568, "decision": "add", "index": 57, "source_area_m2": 0.03287167272376809, "source_faces": 41, "view": "+z"}
{"after": 461, "before": 1191, "decision": "split", "index": 58, "plane": [1, 0.2708681449999999], "source_area_m2": 0.08483232141338493, "source_faces": 79, "view": "+z"}
{"after": 737, "before": 1191, "decision": "split", "index": 58, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570884, "source_faces": 38, "view": "+z"}
{"after": 1184, "before": 1191, "decision": "split", "index": 58, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 943, "before": 1191, "decision": "split", "index": 58, "plane": [1, 0.06960353749999997], "source_area_m2": 0.032517779328995404, "source_faces": 31, "view": "+z"}
{"after": 709, "before": 1191, "decision": "split", "index": 58, "plane": [1, 0.4721327524999997], "source_area_m2": 0.05231454208438952, "source_faces": 58, "view": "+z"}
{"after": 992, "before": 1191, "decision": "split", "index": 58, "plane": [0, 0.021739802500000165], "source_area_m2": 0.036866163422187334, "source_faces": 23, "view": "+z"}
{"after": 936, "before": 1191, "decision": "split", "index": 58, "plane": [0, 0.3661476675], "source_area_m2": 0.03556924611352154, "source_faces": 27, "view": "+z"}
{"after": 1191, "before": 1191, "decision": "no_gain", "index": 58, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 1184, "before": 1191, "decision": "split", "index": 58, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 1093, "before": 1191, "decision": "split", "index": 58, "plane": [1, -0.031028766249999958], "source_area_m2": 0.017750859695387772, "source_faces": 18, "view": "+z"}
{"after": 1041, "before": 1191, "decision": "split", "index": 58, "plane": [1, 0.17023584124999988], "source_area_m2": 0.014766919633607626, "source_faces": 21, "view": "+z"}
{"after": 972, "before": 1191, "decision": "split", "index": 58, "plane": [1, 0.37150044874999966], "source_area_m2": 0.025195310475429125, "source_faces": 40, "view": "+z"}
{"after": 928, "before": 1191, "decision": "add", "index": 58, "source_area_m2": 0.027119231608960404, "source_faces": 32, "view": "+z"}
{"after": 474, "before": 928, "decision": "split", "index": 59, "plane": [0, 0.19394373500000012], "source_area_m2": 0.07243540953570884, "source_faces": 38, "view": "+z"}
{"after": 461, "before": 928, "decision": "split", "index": 59, "plane": [1, 0.1952713949999999], "source_area_m2": 0.06138880030274691, "source_faces": 54, "view": "+z"}
{"after": 921, "before": 928, "decision": "split", "index": 59, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 729, "before": 928, "decision": "split", "index": 59, "plane": [0, 0.021739802500000165], "source_area_m2": 0.036866163422187334, "source_faces": 23, "view": "+z"}
{"after": 673, "before": 928, "decision": "split", "index": 59, "plane": [0, 0.3661476675], "source_area_m2": 0.03556924611352154, "source_faces": 27, "view": "+z"}
{"after": 737, "before": 928, "decision": "split", "index": 59, "plane": [1, 0.03180516249999998], "source_area_m2": 0.026917559086076282, "source_faces": 26, "view": "+z"}
{"after": 652, "before": 928, "decision": "split", "index": 59, "plane": [1, 0.35873762749999977], "source_area_m2": 0.03447124121667063, "source_faces": 36, "view": "+z"}
{"after": 928, "before": 928, "decision": "no_gain", "index": 59, "source_area_m2": 0.0021882579116729024, "source_faces": 2, "view": "+z"}
{"after": 921, "before": 928, "decision": "split", "index": 59, "plane": [0, -0.45773315249999935], "source_area_m2": 0.0007294239067003682, "source_faces": 1, "view": "+z"}
{"after": 861, "before": 928, "decision": "split", "index": 59, "plane": [0, -0.06436216374999976], "source_area_m2": 0.012816205669345337, "source_faces": 10, "view": "+z"}
{"after": 796, "before": 928, "decision": "add", "index": 59, "source_area_m2": 0.024049957752841997, "source_faces": 23, "view": "+z"}
{"after": 329, "before": 796, "decision": "split", "index": 60, "plane": [1, 0.1952713949999999], "source_area_m2": 0.06138880030274691, "source_faces": 54, "view": "+z"}
{"after": 566, "before": 796, "decision": "add", "index": 60, "source_area_m2": 0.029232313176731643, "source_faces": 20, "view": "+z"}
{"after": 99, "before": 566, "decision": "split", "index": 61, "plane": [1, 0.1952713949999999], "source_area_m2": 0.06138880030274691, "source_faces": 54, "view": "+z"}
{"after": 512, "before": 566, "decision": "add", "index": 61, "source_area_m2": 0.013304230330629585, "source_faces": 7, "view": "+z"}
{"after": 45, "before": 512, "decision": "split", "index": 62, "plane": [1, 0.1952713949999999], "source_area_m2": 0.06138880030274691, "source_faces": 54, "view": "+z"}
{"after": 487, "before": 512, "decision": "split", "index": 62, "plane": [0, 0.2522224800000001], "source_area_m2": 0.010067663473639773, "source_faces": 3, "view": "+z"}
{"after": 499, "before": 512, "decision": "split", "index": 62, "plane": [0, 0.0007126200000002226], "source_area_m2": 0.0034163971801572423, "source_faces": 1, "view": "+z"}
{"after": 505, "before": 512, "decision": "split", "index": 62, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 321, "before": 512, "decision": "split", "index": 62, "plane": [1, 0.03180516249999998], "source_area_m2": 0.026917559086076282, "source_faces": 26, "view": "+z"}
{"after": 236, "before": 512, "decision": "split", "index": 62, "plane": [1, 0.35873762749999977], "source_area_m2": 0.03447124121667063, "source_faces": 36, "view": "+z"}
{"after": 501, "before": 512, "decision": "add", "index": 62, "source_area_m2": 0.006690382053974139, "source_faces": 3, "view": "+z"}
{"after": 34, "before": 501, "decision": "split", "index": 63, "plane": [1, 0.1952713949999999], "source_area_m2": 0.06138880030274691, "source_faces": 54, "view": "+z"}
{"after": 487, "before": 501, "decision": "split", "index": 63, "plane": [0, 0.2522224800000001], "source_area_m2": 0.006686899999896702, "source_faces": 2, "view": "+z"}
{"after": 488, "before": 501, "decision": "split", "index": 63, "plane": [0, 0.0007126200000002226], "source_area_m2": 0.0034163971801572423, "source_faces": 1, "view": "+z"}
{"after": 494, "before": 501, "decision": "split", "index": 63, "plane": [0, -0.4793912149999994], "source_area_m2": 0.0029176818183732716, "source_faces": 1, "view": "+z"}
{"after": 310, "before": 501, "decision": "split", "index": 63, "plane": [1, 0.03180516249999998], "source_area_m2": 0.026917559086076286, "source_faces": 26, "view": "+z"}
{"after": 225, "before": 501, "decision": "split", "index": 63, "plane": [1, 0.35873762749999977], "source_area_m2": 0.03447124121667064, "source_faces": 36, "view": "+z"}
{"after": 501, "before": 501, "decision": "no_gain", "index": 63, "source_area_m2": 0.003309957611702945, "source_faces": 1, "view": "+z"}
{"after": 487, "before": 501, "decision": "split", "index": 63, "plane": [0, 0.30191506500000004], "source_area_m2": 0.0033769423881937575, "source_faces": 3, "view": "+z"}
{"after": 492, "before": 501, "decision": "split", "index": 63, "plane": [0, -0.024645309999999757], "source_area_m2": 0.0008541099049203228, "source_faces": 1, "view": "+z"}
{"after": 497, "before": 501, "decision": "add", "index": 63, "source_area_m2": 0.002562287275236917, "source_faces": 2, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 10 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
