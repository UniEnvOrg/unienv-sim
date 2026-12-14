# ABO B07B4ZFD2X: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 28.9734321 of 28.9736529 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 570.91 cm² (1.584%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1462, "before": 3103, "decision": "split", "index": 48, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2533, "before": 3103, "decision": "split", "index": 48, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2754, "before": 3103, "decision": "split", "index": 48, "plane": [1, 0.2765633599999996], "source_area_m2": 0.03095706674547905, "source_faces": 68, "view": "+z"}
{"after": 2782, "before": 3103, "decision": "add", "index": 48, "source_area_m2": 0.013190002125343034, "source_faces": 72, "view": "+z"}
{"after": 1141, "before": 2782, "decision": "split", "index": 49, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2212, "before": 2782, "decision": "split", "index": 49, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2433, "before": 2782, "decision": "split", "index": 49, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2720, "before": 2782, "decision": "add", "index": 49, "source_area_m2": 0.007471978375384446, "source_faces": 14, "view": "+z"}
{"after": 1079, "before": 2720, "decision": "split", "index": 50, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581206, "source_faces": 335, "view": "+z"}
{"after": 2150, "before": 2720, "decision": "split", "index": 50, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2371, "before": 2720, "decision": "split", "index": 50, "plane": [1, 0.2765633599999996], "source_area_m2": 0.03095706674547905, "source_faces": 68, "view": "+z"}
{"after": 2678, "before": 2720, "decision": "add", "index": 50, "source_area_m2": 0.005766254880543515, "source_faces": 8, "view": "+z"}
{"after": 1037, "before": 2678, "decision": "split", "index": 51, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581206, "source_faces": 335, "view": "+z"}
{"after": 2150, "before": 2678, "decision": "split", "index": 51, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273195, "source_faces": 83, "view": "+z"}
{"after": 2329, "before": 2678, "decision": "split", "index": 51, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2654, "before": 2678, "decision": "add", "index": 51, "source_area_m2": 0.0023309334754251843, "source_faces": 7, "view": "+z"}
{"after": 1013, "before": 2654, "decision": "split", "index": 52, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2126, "before": 2654, "decision": "split", "index": 52, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2305, "before": 2654, "decision": "split", "index": 52, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2652, "before": 2654, "decision": "split", "index": 52, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2637, "before": 2654, "decision": "add", "index": 52, "source_area_m2": 0.0007034571390405683, "source_faces": 6, "view": "+z"}
{"after": 996, "before": 2637, "decision": "split", "index": 53, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2109, "before": 2637, "decision": "split", "index": 53, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273195, "source_faces": 83, "view": "+z"}
{"after": 2288, "before": 2637, "decision": "split", "index": 53, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2635, "before": 2637, "decision": "split", "index": 53, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2618, "before": 2637, "decision": "add", "index": 53, "source_area_m2": 0.0006719409218334005, "source_faces": 6, "view": "+z"}
{"after": 977, "before": 2618, "decision": "split", "index": 54, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2090, "before": 2618, "decision": "split", "index": 54, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2269, "before": 2618, "decision": "split", "index": 54, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2616, "before": 2618, "decision": "split", "index": 54, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2603, "before": 2618, "decision": "add", "index": 54, "source_area_m2": 0.0005926965337623481, "source_faces": 2, "view": "+z"}
{"after": 962, "before": 2603, "decision": "split", "index": 55, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2087, "before": 2603, "decision": "split", "index": 55, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2254, "before": 2603, "decision": "split", "index": 55, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2601, "before": 2603, "decision": "split", "index": 55, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2600, "before": 2603, "decision": "add", "index": 55, "source_area_m2": 0.0005168213710211385, "source_faces": 3, "view": "+z"}
{"after": 959, "before": 2600, "decision": "split", "index": 56, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2084, "before": 2600, "decision": "split", "index": 56, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2251, "before": 2600, "decision": "split", "index": 56, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2598, "before": 2600, "decision": "split", "index": 56, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2599, "before": 2600, "decision": "split", "index": 56, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2595, "before": 2600, "decision": "split", "index": 56, "plane": [1, -0.6785019949999999], "source_area_m2": 0.00031362718158721014, "source_faces": 3, "view": "+z"}
{"after": 2593, "before": 2600, "decision": "add", "index": 56, "source_area_m2": 0.0002343973407620143, "source_faces": 1, "view": "+z"}
{"after": 952, "before": 2593, "decision": "split", "index": 57, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2077, "before": 2593, "decision": "split", "index": 57, "plane": [0, 0.309308785], "source_area_m2": 0.045941499972731954, "source_faces": 83, "view": "+z"}
{"after": 2244, "before": 2593, "decision": "split", "index": 57, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2591, "before": 2593, "decision": "split", "index": 57, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2592, "before": 2593, "decision": "split", "index": 57, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2588, "before": 2593, "decision": "split", "index": 57, "plane": [1, -0.6785019949999999], "source_area_m2": 0.0003136271815872101, "source_faces": 3, "view": "+z"}
{"after": 2587, "before": 2593, "decision": "add", "index": 57, "source_area_m2": 0.00020144493027241228, "source_faces": 3, "view": "+z"}
{"after": 951, "before": 2587, "decision": "split", "index": 58, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581206, "source_faces": 335, "view": "+z"}
{"after": 2071, "before": 2587, "decision": "split", "index": 58, "plane": [0, 0.309308785], "source_area_m2": 0.045941499972731954, "source_faces": 83, "view": "+z"}
{"after": 2238, "before": 2587, "decision": "split", "index": 58, "plane": [1, 0.2765633599999996], "source_area_m2": 0.03095706674547905, "source_faces": 68, "view": "+z"}
{"after": 2585, "before": 2587, "decision": "split", "index": 58, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2586, "before": 2587, "decision": "split", "index": 58, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2582, "before": 2587, "decision": "split", "index": 58, "plane": [1, -0.6785019949999999], "source_area_m2": 0.0003136271815872101, "source_faces": 3, "view": "+z"}
{"after": 2585, "before": 2587, "decision": "add", "index": 58, "source_area_m2": 0.00016329292474605078, "source_faces": 2, "view": "+z"}
{"after": 949, "before": 2585, "decision": "split", "index": 59, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2069, "before": 2585, "decision": "split", "index": 59, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273197, "source_faces": 83, "view": "+z"}
{"after": 2236, "before": 2585, "decision": "split", "index": 59, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2583, "before": 2585, "decision": "split", "index": 59, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2584, "before": 2585, "decision": "split", "index": 59, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2580, "before": 2585, "decision": "split", "index": 59, "plane": [1, -0.6785019949999999], "source_area_m2": 0.00031362718158721014, "source_faces": 3, "view": "+z"}
{"after": 2578, "before": 2585, "decision": "add", "index": 59, "source_area_m2": 0.00013718561065466386, "source_faces": 1, "view": "+z"}
{"after": 942, "before": 2578, "decision": "split", "index": 60, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2062, "before": 2578, "decision": "split", "index": 60, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273196, "source_faces": 83, "view": "+z"}
{"after": 2229, "before": 2578, "decision": "split", "index": 60, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2576, "before": 2578, "decision": "split", "index": 60, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2577, "before": 2578, "decision": "split", "index": 60, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2573, "before": 2578, "decision": "split", "index": 60, "plane": [1, -0.6785019949999999], "source_area_m2": 0.00031362718158721014, "source_faces": 3, "view": "+z"}
{"after": 2576, "before": 2578, "decision": "split", "index": 60, "plane": [1, -0.67541358], "source_area_m2": 0.0001099366057197403, "source_faces": 1, "view": "+z"}
{"after": 2577, "before": 2578, "decision": "split", "index": 60, "plane": [0, 0.9043424749999995], "source_area_m2": 0.00010152877268687448, "source_faces": 1, "view": "+z"}
{"after": 2574, "before": 2578, "decision": "add", "index": 60, "source_area_m2": 9.403445011520252e-05, "source_faces": 2, "view": "+z"}
{"after": 941, "before": 2574, "decision": "split", "index": 61, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2058, "before": 2574, "decision": "split", "index": 61, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273195, "source_faces": 83, "view": "+z"}
{"after": 2225, "before": 2574, "decision": "split", "index": 61, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2572, "before": 2574, "decision": "split", "index": 61, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2573, "before": 2574, "decision": "split", "index": 61, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2569, "before": 2574, "decision": "split", "index": 61, "plane": [1, -0.6785019949999999], "source_area_m2": 0.00031362718158721014, "source_faces": 3, "view": "+z"}
{"after": 2572, "before": 2574, "decision": "split", "index": 61, "plane": [1, -0.67541358], "source_area_m2": 0.0001099366057197403, "source_faces": 1, "view": "+z"}
{"after": 2573, "before": 2574, "decision": "split", "index": 61, "plane": [0, 0.9043424749999995], "source_area_m2": 0.00010152877268687448, "source_faces": 1, "view": "+z"}
{"after": 2573, "before": 2574, "decision": "add", "index": 61, "source_area_m2": 7.463782548867904e-05, "source_faces": 1, "view": "+z"}
{"after": 940, "before": 2573, "decision": "split", "index": 62, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2057, "before": 2573, "decision": "split", "index": 62, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273197, "source_faces": 83, "view": "+z"}
{"after": 2224, "before": 2573, "decision": "split", "index": 62, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2571, "before": 2573, "decision": "split", "index": 62, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2572, "before": 2573, "decision": "split", "index": 62, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2568, "before": 2573, "decision": "split", "index": 62, "plane": [1, -0.6785019949999999], "source_area_m2": 0.00031362718158721014, "source_faces": 3, "view": "+z"}
{"after": 2571, "before": 2573, "decision": "split", "index": 62, "plane": [1, -0.67541358], "source_area_m2": 0.0001099366057197403, "source_faces": 1, "view": "+z"}
{"after": 2572, "before": 2573, "decision": "split", "index": 62, "plane": [0, 0.9043424749999995], "source_area_m2": 0.00010152877268687448, "source_faces": 1, "view": "+z"}
{"after": 2571, "before": 2573, "decision": "add", "index": 62, "source_area_m2": 6.684683738454806e-05, "source_faces": 2, "view": "+z"}
{"after": 938, "before": 2571, "decision": "split", "index": 63, "plane": [1, 0.015707344999999758], "source_area_m2": 0.08875431988581205, "source_faces": 335, "view": "+z"}
{"after": 2055, "before": 2571, "decision": "split", "index": 63, "plane": [0, 0.309308785], "source_area_m2": 0.04594149997273197, "source_faces": 83, "view": "+z"}
{"after": 2222, "before": 2571, "decision": "split", "index": 63, "plane": [1, 0.2765633599999996], "source_area_m2": 0.030957066745479045, "source_faces": 68, "view": "+z"}
{"after": 2569, "before": 2571, "decision": "split", "index": 63, "plane": [1, -0.3174722650000001], "source_area_m2": 0.0007986671055481361, "source_faces": 2, "view": "+z"}
{"after": 2570, "before": 2571, "decision": "split", "index": 63, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2566, "before": 2571, "decision": "split", "index": 63, "plane": [1, -0.6785019949999999], "source_area_m2": 0.00031362718158721014, "source_faces": 3, "view": "+z"}
{"after": 2569, "before": 2571, "decision": "split", "index": 63, "plane": [1, -0.67541358], "source_area_m2": 0.0001099366057197403, "source_faces": 1, "view": "+z"}
{"after": 2570, "before": 2571, "decision": "split", "index": 63, "plane": [0, 0.9043424749999995], "source_area_m2": 0.00010152877268687448, "source_faces": 1, "view": "+z"}
{"after": 2570, "before": 2571, "decision": "add", "index": 63, "source_area_m2": 6.153532637363946e-05, "source_faces": 1, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
