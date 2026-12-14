# ABO B07B4Z9Q56: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 17 → 17. Baseline covered scan area 31.6120572 of 31.6120572 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 521.53 cm² (1.115%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1196, "before": 2467, "decision": "split", "index": 48, "plane": [0, 0.31792506500000006], "source_area_m2": 0.1532581386994164, "source_faces": 136, "view": "+z"}
{"after": 1281, "before": 2467, "decision": "split", "index": 48, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107926, "source_faces": 117, "view": "+z"}
{"after": 2456, "before": 2467, "decision": "split", "index": 48, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 2464, "before": 2467, "decision": "add", "index": 48, "source_area_m2": 8.532983601830826e-05, "source_faces": 3, "view": "+z"}
{"after": 1194, "before": 2464, "decision": "split", "index": 49, "plane": [0, 0.31792506500000006], "source_area_m2": 0.1532581386994164, "source_faces": 136, "view": "+z"}
{"after": 1281, "before": 2464, "decision": "split", "index": 49, "plane": [1, 0.2564747949999999], "source_area_m2": 0.1147464860210793, "source_faces": 117, "view": "+z"}
{"after": 2453, "before": 2464, "decision": "split", "index": 49, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 2029, "before": 2464, "decision": "split", "index": 49, "plane": [0, -0.11086516249999973], "source_area_m2": 0.07827540921183289, "source_faces": 42, "view": "+z"}
{"after": 1629, "before": 2464, "decision": "split", "index": 49, "plane": [0, 0.7467152924999998], "source_area_m2": 0.07498272948758349, "source_faces": 106, "view": "+z"}
{"after": 2125, "before": 2464, "decision": "split", "index": 49, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 1620, "before": 2464, "decision": "split", "index": 49, "plane": [1, 0.5870697524999997], "source_area_m2": 0.06576347615989911, "source_faces": 82, "view": "+z"}
{"after": 2461, "before": 2464, "decision": "add", "index": 49, "source_area_m2": 0.0021882563139688635, "source_faces": 2, "view": "+z"}
{"after": 1191, "before": 2461, "decision": "split", "index": 50, "plane": [0, 0.31792506500000006], "source_area_m2": 0.1532581386994164, "source_faces": 136, "view": "+z"}
{"after": 1278, "before": 2461, "decision": "split", "index": 50, "plane": [1, 0.2564747949999999], "source_area_m2": 0.1147464860210793, "source_faces": 117, "view": "+z"}
{"after": 2453, "before": 2461, "decision": "split", "index": 50, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 2026, "before": 2461, "decision": "split", "index": 50, "plane": [0, -0.11086516249999973], "source_area_m2": 0.07827540921183289, "source_faces": 42, "view": "+z"}
{"after": 1626, "before": 2461, "decision": "split", "index": 50, "plane": [0, 0.7467152924999998], "source_area_m2": 0.07498272948758349, "source_faces": 106, "view": "+z"}
{"after": 2122, "before": 2461, "decision": "split", "index": 50, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 1617, "before": 2461, "decision": "split", "index": 50, "plane": [1, 0.5870697524999997], "source_area_m2": 0.06576347615989911, "source_faces": 82, "view": "+z"}
{"after": 2461, "before": 2461, "decision": "no_gain", "index": 50, "source_area_m2": 0.0021882563139688635, "source_faces": 2, "view": "+z"}
{"after": 2453, "before": 2461, "decision": "split", "index": 50, "plane": [0, -0.47468117999999937], "source_area_m2": 0.000729424159977872, "source_faces": 1, "view": "+z"}
{"after": 2342, "before": 2461, "decision": "add", "index": 50, "source_area_m2": 0.025924612285348068, "source_faces": 18, "view": "+z"}
{"after": 1191, "before": 2342, "decision": "split", "index": 51, "plane": [0, 0.5040466849999999], "source_area_m2": 0.12988156718974717, "source_faces": 123, "view": "+z"}
{"after": 1159, "before": 2342, "decision": "split", "index": 51, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107929, "source_faces": 117, "view": "+z"}
{"after": 2334, "before": 2342, "decision": "split", "index": 51, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 1882, "before": 2342, "decision": "split", "index": 51, "plane": [0, 0.1683172675], "source_area_m2": 0.07094639361388949, "source_faces": 41, "view": "+z"}
{"after": 1651, "before": 2342, "decision": "split", "index": 51, "plane": [0, 0.8397761024999996], "source_area_m2": 0.058935173575857654, "source_faces": 94, "view": "+z"}
{"after": 2003, "before": 2342, "decision": "split", "index": 51, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 1498, "before": 2342, "decision": "split", "index": 51, "plane": [1, 0.5870697524999997], "source_area_m2": 0.0657634761598991, "source_faces": 82, "view": "+z"}
{"after": 2342, "before": 2342, "decision": "no_gain", "index": 51, "source_area_m2": 0.0021882563139688635, "source_faces": 2, "view": "+z"}
{"after": 2334, "before": 2342, "decision": "split", "index": 51, "plane": [0, -0.47468117999999937], "source_area_m2": 0.000729424159977872, "source_faces": 1, "view": "+z"}
{"after": 2144, "before": 2342, "decision": "split", "index": 51, "plane": [0, 0.00045255875000012314], "source_area_m2": 0.03563963272937178, "source_faces": 23, "view": "+z"}
{"after": 2080, "before": 2342, "decision": "split", "index": 51, "plane": [0, 0.33618197624999985], "source_area_m2": 0.03530676088451771, "source_faces": 30, "view": "+z"}
{"after": 2034, "before": 2342, "decision": "add", "index": 51, "source_area_m2": 0.02881043651357024, "source_faces": 43, "view": "+z"}
{"after": 851, "before": 2034, "decision": "split", "index": 52, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107929, "source_faces": 117, "view": "+z"}
{"after": 1574, "before": 2034, "decision": "split", "index": 52, "plane": [0, 0.17699570000000012], "source_area_m2": 0.0724354062438193, "source_faces": 38, "view": "+z"}
{"after": 1651, "before": 2034, "decision": "split", "index": 52, "plane": [0, 1.0013519849999994], "source_area_m2": 0.031213337902345772, "source_faces": 61, "view": "+z"}
{"after": 2026, "before": 2034, "decision": "split", "index": 52, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 1695, "before": 2034, "decision": "split", "index": 52, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 1190, "before": 2034, "decision": "split", "index": 52, "plane": [1, 0.5870697524999997], "source_area_m2": 0.0657634761598991, "source_faces": 82, "view": "+z"}
{"after": 1832, "before": 2034, "decision": "split", "index": 52, "plane": [0, 0.004791775000000178], "source_area_m2": 0.03686616009581124, "source_faces": 23, "view": "+z"}
{"after": 1776, "before": 2034, "decision": "split", "index": 52, "plane": [0, 0.349199625], "source_area_m2": 0.03556924614800807, "source_faces": 27, "view": "+z"}
{"after": 1853, "before": 2034, "decision": "split", "index": 52, "plane": [0, 0.9142752174999993], "source_area_m2": 0.015435633679365438, "source_faces": 34, "view": "+z"}
{"after": 1832, "before": 2034, "decision": "add", "index": 52, "source_area_m2": 0.015777704222980336, "source_faces": 43, "view": "+z"}
{"after": 649, "before": 1832, "decision": "split", "index": 53, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107929, "source_faces": 117, "view": "+z"}
{"after": 1372, "before": 1832, "decision": "split", "index": 53, "plane": [0, 0.17699570000000012], "source_area_m2": 0.0724354062438193, "source_faces": 38, "view": "+z"}
{"after": 1651, "before": 1832, "decision": "split", "index": 53, "plane": [0, 0.9233645499999996], "source_area_m2": 0.01638545600365656, "source_faces": 29, "view": "+z"}
{"after": 1824, "before": 1832, "decision": "split", "index": 53, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 1493, "before": 1832, "decision": "split", "index": 53, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 988, "before": 1832, "decision": "split", "index": 53, "plane": [1, 0.5870697524999997], "source_area_m2": 0.06576347615989911, "source_faces": 82, "view": "+z"}
{"after": 1630, "before": 1832, "decision": "split", "index": 53, "plane": [0, 0.004791775000000178], "source_area_m2": 0.036866160095811236, "source_faces": 23, "view": "+z"}
{"after": 1574, "before": 1832, "decision": "split", "index": 53, "plane": [0, 0.349199625], "source_area_m2": 0.03556924614800807, "source_faces": 27, "view": "+z"}
{"after": 1741, "before": 1832, "decision": "add", "index": 53, "source_area_m2": 0.008869394819154648, "source_faces": 19, "view": "+z"}
{"after": 558, "before": 1741, "decision": "split", "index": 54, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107929, "source_faces": 117, "view": "+z"}
{"after": 1281, "before": 1741, "decision": "split", "index": 54, "plane": [0, 0.17699570000000012], "source_area_m2": 0.0724354062438193, "source_faces": 38, "view": "+z"}
{"after": 1651, "before": 1741, "decision": "split", "index": 54, "plane": [0, 0.9524319749999997], "source_area_m2": 0.008694992907048582, "source_faces": 18, "view": "+z"}
{"after": 1733, "before": 1741, "decision": "split", "index": 54, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 1402, "before": 1741, "decision": "split", "index": 54, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 897, "before": 1741, "decision": "split", "index": 54, "plane": [1, 0.5870697524999997], "source_area_m2": 0.0657634761598991, "source_faces": 82, "view": "+z"}
{"after": 1539, "before": 1741, "decision": "split", "index": 54, "plane": [0, 0.004791775000000178], "source_area_m2": 0.036866160095811236, "source_faces": 23, "view": "+z"}
{"after": 1483, "before": 1741, "decision": "split", "index": 54, "plane": [0, 0.349199625], "source_area_m2": 0.03556924614800808, "source_faces": 27, "view": "+z"}
{"after": 1705, "before": 1741, "decision": "add", "index": 54, "source_area_m2": 0.0038268692809607127, "source_faces": 15, "view": "+z"}
{"after": 522, "before": 1705, "decision": "split", "index": 55, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107927, "source_faces": 117, "view": "+z"}
{"after": 1245, "before": 1705, "decision": "split", "index": 55, "plane": [0, 0.17699570000000012], "source_area_m2": 0.0724354062438193, "source_faces": 38, "view": "+z"}
{"after": 1651, "before": 1705, "decision": "add", "index": 55, "source_area_m2": 0.006058710455931985, "source_faces": 13, "view": "+z"}
{"after": 468, "before": 1651, "decision": "split", "index": 56, "plane": [1, 0.2564747949999999], "source_area_m2": 0.11474648602107929, "source_faces": 117, "view": "+z"}
{"after": 1191, "before": 1651, "decision": "split", "index": 56, "plane": [0, 0.17699570000000012], "source_area_m2": 0.0724354062438193, "source_faces": 38, "view": "+z"}
{"after": 1643, "before": 1651, "decision": "split", "index": 56, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 1312, "before": 1651, "decision": "split", "index": 56, "plane": [1, -0.0741201624999999], "source_area_m2": 0.04898300986118018, "source_faces": 45, "view": "+z"}
{"after": 807, "before": 1651, "decision": "split", "index": 56, "plane": [1, 0.5870697524999997], "source_area_m2": 0.06576347615989911, "source_faces": 82, "view": "+z"}
{"after": 1449, "before": 1651, "decision": "split", "index": 56, "plane": [0, 0.004791775000000178], "source_area_m2": 0.03686616009581124, "source_faces": 23, "view": "+z"}
{"after": 1393, "before": 1651, "decision": "split", "index": 56, "plane": [0, 0.349199625], "source_area_m2": 0.03556924614800807, "source_faces": 27, "view": "+z"}
{"after": 1651, "before": 1651, "decision": "no_gain", "index": 56, "source_area_m2": 0.0021882563139688635, "source_faces": 2, "view": "+z"}
{"after": 1643, "before": 1651, "decision": "split", "index": 56, "plane": [0, -0.47468117999999937], "source_area_m2": 0.000729424159977872, "source_faces": 1, "view": "+z"}
{"after": 1541, "before": 1651, "decision": "split", "index": 56, "plane": [1, -0.23941764124999976], "source_area_m2": 0.018564320813498958, "source_faces": 16, "view": "+z"}
{"after": 1422, "before": 1651, "decision": "split", "index": 56, "plane": [1, 0.09117731624999997], "source_area_m2": 0.030418689047681212, "source_faces": 35, "view": "+z"}
{"after": 1276, "before": 1651, "decision": "split", "index": 56, "plane": [1, 0.4217722737499996], "source_area_m2": 0.033563065820992874, "source_faces": 47, "view": "+z"}
{"after": 1182, "before": 1651, "decision": "add", "index": 56, "source_area_m2": 0.03220041033890623, "source_faces": 47, "view": "+z"}
{"after": 468, "before": 1182, "decision": "split", "index": 57, "plane": [1, 0.10998669500000005], "source_area_m2": 0.08488803154767596, "source_faces": 78, "view": "+z"}
{"after": 722, "before": 1182, "decision": "split", "index": 57, "plane": [0, 0.17699570000000012], "source_area_m2": 0.07243540624381932, "source_faces": 38, "view": "+z"}
{"after": 1174, "before": 1182, "decision": "split", "index": 57, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 948, "before": 1182, "decision": "split", "index": 57, "plane": [1, -0.1473642124999998], "source_area_m2": 0.038299166773166894, "source_faces": 32, "view": "+z"}
{"after": 702, "before": 1182, "decision": "split", "index": 57, "plane": [1, 0.3673376024999999], "source_area_m2": 0.046588864774509076, "source_faces": 54, "view": "+z"}
{"after": 980, "before": 1182, "decision": "split", "index": 57, "plane": [0, 0.004791775000000178], "source_area_m2": 0.03686616009581124, "source_faces": 23, "view": "+z"}
{"after": 924, "before": 1182, "decision": "split", "index": 57, "plane": [0, 0.349199625], "source_area_m2": 0.03556924614800807, "source_faces": 27, "view": "+z"}
{"after": 1182, "before": 1182, "decision": "no_gain", "index": 57, "source_area_m2": 0.0021882563139688635, "source_faces": 2, "view": "+z"}
{"after": 1174, "before": 1182, "decision": "split", "index": 57, "plane": [0, -0.47468117999999937], "source_area_m2": 0.000729424159977872, "source_faces": 1, "view": "+z"}
{"after": 1094, "before": 1182, "decision": "add", "index": 57, "source_area_m2": 0.014567211415860239, "source_faces": 14, "view": "+z"}
{"after": 634, "before": 1094, "decision": "split", "index": 58, "plane": [0, 0.17699570000000012], "source_area_m2": 0.07243540624381932, "source_faces": 38, "view": "+z"}
{"after": 471, "before": 1094, "decision": "split", "index": 58, "plane": [1, 0.21648151499999996], "source_area_m2": 0.07077313381067266, "source_faces": 67, "view": "+z"}
{"after": 1086, "before": 1094, "decision": "split", "index": 58, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 1091, "before": 1094, "decision": "add", "index": 58, "source_area_m2": 0.002037436820934941, "source_faces": 1, "view": "+z"}
{"after": 631, "before": 1091, "decision": "split", "index": 59, "plane": [0, 0.17699570000000012], "source_area_m2": 0.07243540624381932, "source_faces": 38, "view": "+z"}
{"after": 468, "before": 1091, "decision": "split", "index": 59, "plane": [1, 0.21648151499999996], "source_area_m2": 0.07077313381067264, "source_faces": 67, "view": "+z"}
{"after": 1083, "before": 1091, "decision": "split", "index": 59, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 889, "before": 1091, "decision": "split", "index": 59, "plane": [0, 0.004791775000000178], "source_area_m2": 0.03686616009581124, "source_faces": 23, "view": "+z"}
{"after": 833, "before": 1091, "decision": "split", "index": 59, "plane": [0, 0.349199625], "source_area_m2": 0.03556924614800807, "source_faces": 27, "view": "+z"}
{"after": 870, "before": 1091, "decision": "split", "index": 59, "plane": [1, 0.012378017500000029], "source_area_m2": 0.031942151739459586, "source_faces": 29, "view": "+z"}
{"after": 689, "before": 1091, "decision": "split", "index": 59, "plane": [1, 0.42058501249999974], "source_area_m2": 0.03883098207121305, "source_faces": 46, "view": "+z"}
{"after": 1091, "before": 1091, "decision": "no_gain", "index": 59, "source_area_m2": 0.0021882563139688635, "source_faces": 2, "view": "+z"}
{"after": 1083, "before": 1091, "decision": "split", "index": 59, "plane": [0, -0.47468117999999937], "source_area_m2": 0.000729424159977872, "source_faces": 1, "view": "+z"}
{"after": 1021, "before": 1091, "decision": "split", "index": 59, "plane": [0, -0.08131018749999976], "source_area_m2": 0.012816203747517173, "source_faces": 10, "view": "+z"}
{"after": 959, "before": 1091, "decision": "add", "index": 59, "source_area_m2": 0.024049956348294054, "source_faces": 23, "view": "+z"}
{"after": 336, "before": 959, "decision": "split", "index": 60, "plane": [1, 0.21648151499999996], "source_area_m2": 0.07077313381067264, "source_faces": 67, "view": "+z"}
{"after": 726, "before": 959, "decision": "add", "index": 60, "source_area_m2": 0.029232311297998255, "source_faces": 20, "view": "+z"}
{"after": 103, "before": 726, "decision": "split", "index": 61, "plane": [1, 0.21648151499999996], "source_area_m2": 0.07077313381067264, "source_faces": 67, "view": "+z"}
{"after": 669, "before": 726, "decision": "add", "index": 61, "source_area_m2": 0.01330423016770074, "source_faces": 7, "view": "+z"}
{"after": 46, "before": 669, "decision": "split", "index": 62, "plane": [1, 0.21648151499999996], "source_area_m2": 0.07077313381067264, "source_faces": 67, "view": "+z"}
{"after": 644, "before": 669, "decision": "split", "index": 62, "plane": [0, 0.23527446500000007], "source_area_m2": 0.010067663474118511, "source_faces": 3, "view": "+z"}
{"after": 656, "before": 669, "decision": "split", "index": 62, "plane": [0, -0.01623538999999977], "source_area_m2": 0.0034163971801572427, "source_faces": 1, "view": "+z"}
{"after": 661, "before": 669, "decision": "split", "index": 62, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 448, "before": 669, "decision": "split", "index": 62, "plane": [1, 0.012378017500000029], "source_area_m2": 0.03194215173945959, "source_faces": 29, "view": "+z"}
{"after": 267, "before": 669, "decision": "split", "index": 62, "plane": [1, 0.42058501249999974], "source_area_m2": 0.03883098207121305, "source_faces": 46, "view": "+z"}
{"after": 657, "before": 669, "decision": "add", "index": 62, "source_area_m2": 0.006690382390724664, "source_faces": 3, "view": "+z"}
{"after": 34, "before": 657, "decision": "split", "index": 63, "plane": [1, 0.21648151499999996], "source_area_m2": 0.07077313381067264, "source_faces": 67, "view": "+z"}
{"after": 644, "before": 657, "decision": "split", "index": 63, "plane": [0, -0.01623538999999977], "source_area_m2": 0.0034163971801572427, "source_faces": 1, "view": "+z"}
{"after": 644, "before": 657, "decision": "split", "index": 63, "plane": [0, 0.285469715], "source_area_m2": 0.0033096214935262225, "source_faces": 1, "view": "+z"}
{"after": 649, "before": 657, "decision": "split", "index": 63, "plane": [0, -0.49633924999999945], "source_area_m2": 0.002917680473946734, "source_faces": 1, "view": "+z"}
{"after": 436, "before": 657, "decision": "split", "index": 63, "plane": [1, 0.012378017500000029], "source_area_m2": 0.031942151739459586, "source_faces": 29, "view": "+z"}
{"after": 255, "before": 657, "decision": "split", "index": 63, "plane": [1, 0.42058501249999974], "source_area_m2": 0.03883098207121305, "source_faces": 46, "view": "+z"}
{"after": 648, "before": 657, "decision": "split", "index": 63, "plane": [0, -0.041593319999999746], "source_area_m2": 0.0008541099049203261, "source_faces": 1, "view": "+z"}
{"after": 653, "before": 657, "decision": "add", "index": 63, "source_area_m2": 0.0025622872752369195, "source_faces": 2, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 17 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.

Baseline retry: 10 µm collision coordinate quantization before hulling; up to 64 components. Original visual unchanged.
