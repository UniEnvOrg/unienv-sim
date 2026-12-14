# ABO B07B4W5T8N: grey bed with upholstered headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 11 → 32 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 19.0123937 of 19.0601467 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 512.88 cm² (1.289%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1429, "before": 2595, "decision": "split", "index": 11, "plane": [1, -0.31260516999999993], "source_area_m2": 0.11037742252372981, "source_faces": 138, "view": "+z"}
{"after": 1538, "before": 2595, "decision": "split", "index": 11, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 2486, "before": 2595, "decision": "add", "index": 11, "source_area_m2": 0.02040768941404905, "source_faces": 3, "view": "+z"}
{"after": 1320, "before": 2486, "decision": "split", "index": 12, "plane": [1, -0.31260516999999993], "source_area_m2": 0.11037742252372981, "source_faces": 138, "view": "+z"}
{"after": 1429, "before": 2486, "decision": "split", "index": 12, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 2416, "before": 2486, "decision": "add", "index": 12, "source_area_m2": 0.013434439917668505, "source_faces": 2, "view": "+z"}
{"after": 1250, "before": 2416, "decision": "split", "index": 13, "plane": [1, -0.31260516999999993], "source_area_m2": 0.11037742252372981, "source_faces": 138, "view": "+z"}
{"after": 1359, "before": 2416, "decision": "split", "index": 13, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 2309, "before": 2416, "decision": "add", "index": 13, "source_area_m2": 0.013374331927614279, "source_faces": 2, "view": "+z"}
{"after": 1143, "before": 2309, "decision": "split", "index": 14, "plane": [1, -0.31260516999999993], "source_area_m2": 0.11037742252372981, "source_faces": 138, "view": "+z"}
{"after": 1252, "before": 2309, "decision": "split", "index": 14, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 2255, "before": 2309, "decision": "add", "index": 14, "source_area_m2": 0.006802563897102579, "source_faces": 2, "view": "+z"}
{"after": 1089, "before": 2255, "decision": "split", "index": 15, "plane": [1, -0.31260516999999993], "source_area_m2": 0.11037742252372981, "source_faces": 138, "view": "+z"}
{"after": 1198, "before": 2255, "decision": "split", "index": 15, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 2221, "before": 2255, "decision": "add", "index": 15, "source_area_m2": 0.0037777223186715786, "source_faces": 2, "view": "+z"}
{"after": 1055, "before": 2221, "decision": "split", "index": 16, "plane": [1, -0.31260516999999993], "source_area_m2": 0.1103774225237298, "source_faces": 138, "view": "+z"}
{"after": 1164, "before": 2221, "decision": "split", "index": 16, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 2220, "before": 2221, "decision": "add", "index": 16, "source_area_m2": 0.00018296086580105796, "source_faces": 1, "view": "+z"}
{"after": 1054, "before": 2220, "decision": "split", "index": 17, "plane": [1, -0.31260516999999993], "source_area_m2": 0.11037742252372978, "source_faces": 138, "view": "+z"}
{"after": 1163, "before": 2220, "decision": "split", "index": 17, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 1385, "before": 2220, "decision": "split", "index": 17, "plane": [1, -0.7052789475], "source_area_m2": 0.06633942547166334, "source_faces": 117, "view": "+z"}
{"after": 1889, "before": 2220, "decision": "add", "index": 17, "source_area_m2": 0.044037997052066465, "source_faces": 35, "view": "+z"}
{"after": 832, "before": 1889, "decision": "split", "index": 18, "plane": [0, 0.17650263000000002], "source_area_m2": 0.08593026628210067, "source_faces": 117, "view": "+z"}
{"after": 1054, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.669557095], "source_area_m2": 0.07090141402820496, "source_faces": 111, "view": "+z"}
{"after": 1609, "before": 1889, "decision": "split", "index": 18, "plane": [0, -0.1424684], "source_area_m2": 0.03421317667947624, "source_faces": 45, "view": "+z"}
{"after": 1112, "before": 1889, "decision": "split", "index": 18, "plane": [0, 0.49547366000000004], "source_area_m2": 0.051717089602624444, "source_faces": 80, "view": "+z"}
{"after": 1401, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.8837549100000001], "source_area_m2": 0.03683760668248981, "source_faces": 83, "view": "+z"}
{"after": 1542, "before": 1889, "decision": "split", "index": 18, "plane": [1, -0.45535928], "source_area_m2": 0.03406380734571514, "source_faces": 40, "view": "+z"}
{"after": 1795, "before": 1889, "decision": "add", "index": 18, "source_area_m2": 0.014721716242718256, "source_faces": 20, "view": "+z"}
{"after": 960, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.669557095], "source_area_m2": 0.07090141402820496, "source_faces": 111, "view": "+z"}
{"after": 847, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.322474285], "source_area_m2": 0.06923735699106738, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1795, "decision": "split", "index": 19, "plane": [0, -0.11638218], "source_area_m2": 0.0023161162647381125, "source_faces": 2, "view": "+z"}
{"after": 1307, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.8837549100000001], "source_area_m2": 0.03683760668248981, "source_faces": 83, "view": "+z"}
{"after": 1448, "before": 1795, "decision": "split", "index": 19, "plane": [1, -0.45535928], "source_area_m2": 0.03406380734571514, "source_faces": 40, "view": "+z"}
{"after": 1488, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.07648908250000001], "source_area_m2": 0.029315521537604566, "source_faces": 41, "view": "+z"}
{"after": 1154, "before": 1795, "decision": "split", "index": 19, "plane": [0, 0.5684594875000001], "source_area_m2": 0.03992183545346282, "source_faces": 73, "view": "+z"}
{"after": 1788, "before": 1795, "decision": "add", "index": 19, "source_area_m2": 0.001183044184806291, "source_faces": 3, "view": "+z"}
{"after": 953, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.669557095], "source_area_m2": 0.07090141402820496, "source_faces": 111, "view": "+z"}
{"after": 840, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.322474285], "source_area_m2": 0.0692373569910674, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1788, "decision": "split", "index": 20, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 1300, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.8837549100000001], "source_area_m2": 0.03683760668248981, "source_faces": 83, "view": "+z"}
{"after": 1441, "before": 1788, "decision": "split", "index": 20, "plane": [1, -0.45535928], "source_area_m2": 0.03406380734571514, "source_faces": 40, "view": "+z"}
{"after": 1481, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.07648908250000001], "source_area_m2": 0.029315521537604566, "source_faces": 41, "view": "+z"}
{"after": 1147, "before": 1788, "decision": "split", "index": 20, "plane": [0, 0.5684594875000001], "source_area_m2": 0.03992183545346282, "source_faces": 73, "view": "+z"}
{"after": 1782, "before": 1788, "decision": "add", "index": 20, "source_area_m2": 0.0008876590520831162, "source_faces": 2, "view": "+z"}
{"after": 947, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.669557095], "source_area_m2": 0.07090141402820496, "source_faces": 111, "view": "+z"}
{"after": 834, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.322474285], "source_area_m2": 0.0692373569910674, "source_faces": 98, "view": "+z"}
{"after": 1780, "before": 1782, "decision": "split", "index": 21, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 1294, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.8837549100000001], "source_area_m2": 0.03683760668248981, "source_faces": 83, "view": "+z"}
{"after": 1435, "before": 1782, "decision": "split", "index": 21, "plane": [1, -0.45535928], "source_area_m2": 0.03406380734571514, "source_faces": 40, "view": "+z"}
{"after": 1475, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.07648908250000001], "source_area_m2": 0.029315521537604566, "source_faces": 41, "view": "+z"}
{"after": 1141, "before": 1782, "decision": "split", "index": 21, "plane": [0, 0.5684594875000001], "source_area_m2": 0.03992183545346282, "source_faces": 73, "view": "+z"}
{"after": 1782, "before": 1782, "decision": "no_gain", "index": 21, "source_area_m2": 0.0008876590520831162, "source_faces": 2, "view": "+z"}
{"after": 1780, "before": 1782, "decision": "split", "index": 21, "plane": [0, -0.07667279], "source_area_m2": 0.00029594678487976475, "source_faces": 1, "view": "+z"}
{"after": 1534, "before": 1782, "decision": "add", "index": 21, "source_area_m2": 0.018216088319272974, "source_faces": 55, "view": "+z"}
{"after": 589, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.322474285], "source_area_m2": 0.0692373569910674, "source_faces": 98, "view": "+z"}
{"after": 947, "before": 1534, "decision": "split", "index": 22, "plane": [1, -0.56204891], "source_area_m2": 0.052625557233334404, "source_faces": 60, "view": "+z"}
{"after": 1532, "before": 1534, "decision": "split", "index": 22, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 1227, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.07648908250000001], "source_area_m2": 0.029315521537604562, "source_faces": 41, "view": "+z"}
{"after": 896, "before": 1534, "decision": "split", "index": 22, "plane": [0, 0.5684594875000001], "source_area_m2": 0.03992183545346281, "source_faces": 73, "view": "+z"}
{"after": 1184, "before": 1534, "decision": "add", "index": 22, "source_area_m2": 0.02610292177964994, "source_faces": 44, "view": "+z"}
{"after": 239, "before": 1184, "decision": "split", "index": 23, "plane": [0, 0.322474285], "source_area_m2": 0.06923735699106738, "source_faces": 98, "view": "+z"}
{"after": 947, "before": 1184, "decision": "add", "index": 23, "source_area_m2": 0.02804347985194564, "source_faces": 25, "view": "+z"}
{"after": 2, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.322474285], "source_area_m2": 0.0692373569910674, "source_faces": 98, "view": "+z"}
{"after": 945, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 640, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.07648908250000001], "source_area_m2": 0.029315521537604566, "source_faces": 41, "view": "+z"}
{"after": 309, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.5684594875000001], "source_area_m2": 0.03992183545346281, "source_faces": 73, "view": "+z"}
{"after": 947, "before": 947, "decision": "no_gain", "index": 24, "source_area_m2": 0.0008876590520831162, "source_faces": 2, "view": "+z"}
{"after": 945, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.07667279], "source_area_m2": 0.00029594678487976475, "source_faces": 1, "view": "+z"}
{"after": 851, "before": 947, "decision": "split", "index": 24, "plane": [0, -0.04650351874999999], "source_area_m2": 0.011644144100537214, "source_faces": 18, "view": "+z"}
{"after": 736, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.19948168375000003], "source_area_m2": 0.017671377437067353, "source_faces": 31, "view": "+z"}
{"after": 658, "before": 947, "decision": "split", "index": 24, "plane": [0, 0.44546688625], "source_area_m2": 0.01947247015521592, "source_faces": 46, "view": "+z"}
{"after": 598, "before": 947, "decision": "add", "index": 24, "source_area_m2": 0.020449365298246886, "source_faces": 39, "view": "+z"}
{"after": 2, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.20777346000000002], "source_area_m2": 0.04999940270570513, "source_faces": 68, "view": "+z"}
{"after": 596, "before": 598, "decision": "split", "index": 25, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 403, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.019138670000000014], "source_area_m2": 0.019347474097870694, "source_faces": 26, "view": "+z"}
{"after": 197, "before": 598, "decision": "split", "index": 25, "plane": [0, 0.39640825], "source_area_m2": 0.030651928607834437, "source_faces": 50, "view": "+z"}
{"after": 598, "before": 598, "decision": "no_gain", "index": 25, "source_area_m2": 0.0008876590520831162, "source_faces": 2, "view": "+z"}
{"after": 596, "before": 598, "decision": "split", "index": 25, "plane": [0, -0.07667279], "source_area_m2": 0.00029594678487976475, "source_faces": 1, "view": "+z"}
{"after": 534, "before": 598, "decision": "add", "index": 25, "source_area_m2": 0.008255844962224718, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.289198875], "source_area_m2": 0.042174654411952436, "source_faces": 59, "view": "+z"}
{"after": 532, "before": 534, "decision": "split", "index": 26, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 331, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.1412767925], "source_area_m2": 0.017584835516226, "source_faces": 32, "view": "+z"}
{"after": 205, "before": 534, "decision": "split", "index": 26, "plane": [0, 0.4371209575], "source_area_m2": 0.02458981889572644, "source_faces": 43, "view": "+z"}
{"after": 534, "before": 534, "decision": "no_gain", "index": 26, "source_area_m2": 0.0008876590520831162, "source_faces": 2, "view": "+z"}
{"after": 532, "before": 534, "decision": "split", "index": 26, "plane": [0, -0.07667279], "source_area_m2": 0.00029594678487976475, "source_faces": 1, "view": "+z"}
{"after": 454, "before": 534, "decision": "add", "index": 26, "source_area_m2": 0.007632791071014983, "source_faces": 13, "view": "+z"}
{"after": 2, "before": 454, "decision": "split", "index": 27, "plane": [0, 0.34879682], "source_area_m2": 0.03528503447940741, "source_faces": 51, "view": "+z"}
{"after": 452, "before": 454, "decision": "split", "index": 27, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 261, "before": 454, "decision": "split", "index": 27, "plane": [0, 0.23067371], "source_area_m2": 0.017465174390529435, "source_faces": 31, "view": "+z"}
{"after": 195, "before": 454, "decision": "add", "index": 27, "source_area_m2": 0.017819860088877974, "source_faces": 34, "view": "+z"}
{"after": 2, "before": 195, "decision": "split", "index": 28, "plane": [0, 0.24458427], "source_area_m2": 0.0185821039707841, "source_faces": 25, "view": "+z"}
{"after": 193, "before": 195, "decision": "split", "index": 28, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 116, "before": 195, "decision": "add", "index": 28, "source_area_m2": 0.006861962402926831, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 116, "decision": "split", "index": 29, "plane": [0, 0.29896802499999997], "source_area_m2": 0.013158184971859433, "source_faces": 18, "view": "+z"}
{"after": 114, "before": 116, "decision": "split", "index": 29, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 60, "before": 116, "decision": "add", "index": 29, "source_area_m2": 0.0064176966559673235, "source_faces": 17, "view": "+z"}
{"after": 12, "before": 60, "decision": "add", "index": 30, "source_area_m2": 0.005443572705345628, "source_faces": 9, "view": "+z"}
{"after": 2, "before": 12, "decision": "add", "index": 31, "source_area_m2": 0.0033441309621516984, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.0903028], "source_area_m2": 0.0011836058369628817, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 32, "source_area_m2": 0.0008876590520831162, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [0, -0.07667279], "source_area_m2": 0.00029594678487976475, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 32, "plane": [2, 0.5480388638116586], "source_area_m2": 0.0002219600886598243, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 32, "source_area_m2": 7.398669621994193e-05, "source_faces": 1, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 0.0001479223061346504, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 32, "source_area_m2": 7.403778252517386e-05, "source_faces": 3, "view": "+z"}
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4vy14v`. Separate package, not an alias.
