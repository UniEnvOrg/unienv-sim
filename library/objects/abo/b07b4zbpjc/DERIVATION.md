# ABO B07B4ZBPJC: cream bed with upholstered headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

41 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 12 → 41 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 26.9298401 of 26.9775931 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 486.34 cm² (1.229%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1314, "before": 2468, "decision": "split", "index": 12, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129544, "source_faces": 291, "view": "+z"}
{"after": 2451, "before": 2468, "decision": "add", "index": 12, "source_area_m2": 0.00888770846307508, "source_faces": 2, "view": "+z"}
{"after": 1297, "before": 2451, "decision": "split", "index": 13, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129543, "source_faces": 291, "view": "+z"}
{"after": 2429, "before": 2451, "decision": "split", "index": 13, "plane": [2, 0.54408206], "source_area_m2": 0.007820639274816998, "source_faces": 3, "view": "+z"}
{"after": 2394, "before": 2451, "decision": "add", "index": 13, "source_area_m2": 0.00638192992626843, "source_faces": 6, "view": "+z"}
{"after": 1240, "before": 2394, "decision": "split", "index": 14, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129544, "source_faces": 291, "view": "+z"}
{"after": 2372, "before": 2394, "decision": "split", "index": 14, "plane": [2, 0.54408206], "source_area_m2": 0.007820639274816998, "source_faces": 3, "view": "+z"}
{"after": 2392, "before": 2394, "decision": "add", "index": 14, "source_area_m2": 0.00257307867965839, "source_faces": 1, "view": "+z"}
{"after": 1238, "before": 2392, "decision": "split", "index": 15, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129543, "source_faces": 291, "view": "+z"}
{"after": 2370, "before": 2392, "decision": "split", "index": 15, "plane": [2, 0.54408206], "source_area_m2": 0.007820639274816996, "source_faces": 3, "view": "+z"}
{"after": 2391, "before": 2392, "decision": "add", "index": 15, "source_area_m2": 3.734043788540048e-05, "source_faces": 1, "view": "+z"}
{"after": 1237, "before": 2391, "decision": "split", "index": 16, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129544, "source_faces": 291, "view": "+z"}
{"after": 2369, "before": 2391, "decision": "split", "index": 16, "plane": [2, 0.54408206], "source_area_m2": 0.007820639274816996, "source_faces": 3, "view": "+z"}
{"after": 1381, "before": 2391, "decision": "split", "index": 16, "plane": [0, 0.265250505], "source_area_m2": 0.26458230831558915, "source_faces": 252, "view": "+z"}
{"after": 1941, "before": 2391, "decision": "split", "index": 16, "plane": [1, 0.2589010325], "source_area_m2": 0.14240758839736523, "source_faces": 55, "view": "+z"}
{"after": 2380, "before": 2391, "decision": "add", "index": 16, "source_area_m2": 0.0032608424856558267, "source_faces": 4, "view": "+z"}
{"after": 1226, "before": 2380, "decision": "split", "index": 17, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129544, "source_faces": 291, "view": "+z"}
{"after": 2374, "before": 2380, "decision": "add", "index": 17, "source_area_m2": 0.0026142566240843833, "source_faces": 1, "view": "+z"}
{"after": 1220, "before": 2374, "decision": "split", "index": 18, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129544, "source_faces": 291, "view": "+z"}
{"after": 2369, "before": 2374, "decision": "add", "index": 18, "source_area_m2": 0.002605438116974997, "source_faces": 1, "view": "+z"}
{"after": 1215, "before": 2369, "decision": "split", "index": 19, "plane": [1, -0.18441968999999997], "source_area_m2": 0.4069898967129543, "source_faces": 291, "view": "+z"}
{"after": 1370, "before": 2369, "decision": "split", "index": 19, "plane": [0, 0.265250505], "source_area_m2": 0.26458230831558915, "source_faces": 252, "view": "+z"}
{"after": 1919, "before": 2369, "decision": "split", "index": 19, "plane": [1, 0.2589010325], "source_area_m2": 0.1424075883973652, "source_faces": 55, "view": "+z"}
{"after": 2002, "before": 2369, "decision": "split", "index": 19, "plane": [0, 0.0017654475000000152], "source_area_m2": 0.04376837300444584, "source_faces": 52, "view": "+z"}
{"after": 1082, "before": 2369, "decision": "split", "index": 19, "plane": [1, -0.6269748475], "source_area_m2": 0.22081393531114332, "source_faces": 212, "view": "+z"}
{"after": 2080, "before": 2369, "decision": "split", "index": 19, "plane": [1, 0.03724067125000001], "source_area_m2": 0.08429237393420522, "source_faces": 43, "view": "+z"}
{"after": 2208, "before": 2369, "decision": "split", "index": 19, "plane": [1, 0.48056139375], "source_area_m2": 0.05811521446315999, "source_faces": 22, "view": "+z"}
{"after": 2242, "before": 2369, "decision": "split", "index": 19, "plane": [0, -0.12997708125], "source_area_m2": 0.018894653164567187, "source_faces": 23, "view": "+z"}
{"after": 2129, "before": 2369, "decision": "split", "index": 19, "plane": [0, 0.13350797625000002], "source_area_m2": 0.02487371983987865, "source_faces": 37, "view": "+z"}
{"after": 1387, "before": 2369, "decision": "split", "index": 19, "plane": [0, 0.5285772525], "source_area_m2": 0.12644736459413863, "source_faces": 164, "view": "+z"}
{"after": 2001, "before": 2369, "decision": "split", "index": 19, "plane": [1, -0.40569726874999995], "source_area_m2": 0.0943665707170047, "source_faces": 64, "view": "+z"}
{"after": 2215, "before": 2369, "decision": "add", "index": 19, "source_area_m2": 0.04577236015464795, "source_faces": 28, "view": "+z"}
{"after": 1230, "before": 2215, "decision": "split", "index": 20, "plane": [0, 0.265250505], "source_area_m2": 0.27140098982924216, "source_faces": 245, "view": "+z"}
{"after": 1919, "before": 2215, "decision": "split", "index": 20, "plane": [1, 0.34251619], "source_area_m2": 0.10369676083280138, "source_faces": 34, "view": "+z"}
{"after": 1848, "before": 2215, "decision": "split", "index": 20, "plane": [0, 0.0017654475000000152], "source_area_m2": 0.04376837300444584, "source_faces": 52, "view": "+z"}
{"after": 959, "before": 2215, "decision": "add", "index": 20, "source_area_m2": 0.2276326168247963, "source_faces": 205, "view": "+z"}
{"after": 663, "before": 959, "decision": "split", "index": 21, "plane": [1, 0.34251619], "source_area_m2": 0.1036967608328014, "source_faces": 34, "view": "+z"}
{"after": 663, "before": 959, "decision": "split", "index": 21, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667217, "source_faces": 63, "view": "+z"}
{"after": 592, "before": 959, "decision": "split", "index": 21, "plane": [0, 0.01929084], "source_area_m2": 0.04530011832858066, "source_faces": 47, "view": "+z"}
{"after": 776, "before": 959, "decision": "split", "index": 21, "plane": [1, 0.1626634075], "source_area_m2": 0.05726680333808357, "source_faces": 22, "view": "+z"}
{"after": 846, "before": 959, "decision": "add", "index": 21, "source_area_m2": 0.04642995749471783, "source_faces": 22, "view": "+z"}
{"after": 550, "before": 846, "decision": "split", "index": 22, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667216, "source_faces": 63, "view": "+z"}
{"after": 663, "before": 846, "decision": "split", "index": 22, "plane": [1, 0.16357436], "source_area_m2": 0.057624249711710804, "source_faces": 20, "view": "+z"}
{"after": 479, "before": 846, "decision": "split", "index": 22, "plane": [0, 0.01929084], "source_area_m2": 0.045300118328580656, "source_faces": 47, "view": "+z"}
{"after": 626, "before": 846, "decision": "split", "index": 22, "plane": [1, -0.917227175], "source_area_m2": 0.03998016800553252, "source_faces": 55, "view": "+z"}
{"after": 770, "before": 846, "decision": "split", "index": 22, "plane": [1, -0.612621515], "source_area_m2": 0.023673516771139633, "source_faces": 14, "view": "+z"}
{"after": 771, "before": 846, "decision": "add", "index": 22, "source_area_m2": 0.032135611780017725, "source_faces": 13, "view": "+z"}
{"after": 475, "before": 771, "decision": "split", "index": 23, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667216, "source_faces": 63, "view": "+z"}
{"after": 404, "before": 771, "decision": "split", "index": 23, "plane": [0, 0.01929084], "source_area_m2": 0.045300118328580656, "source_faces": 47, "view": "+z"}
{"after": 663, "before": 771, "decision": "split", "index": 23, "plane": [1, 0.209926365], "source_area_m2": 0.03385333741883466, "source_faces": 13, "view": "+z"}
{"after": 551, "before": 771, "decision": "split", "index": 23, "plane": [1, -0.917227175], "source_area_m2": 0.03998016800553252, "source_faces": 55, "view": "+z"}
{"after": 695, "before": 771, "decision": "split", "index": 23, "plane": [1, -0.612621515], "source_area_m2": 0.02367351677113963, "source_faces": 14, "view": "+z"}
{"after": 629, "before": 771, "decision": "split", "index": 23, "plane": [0, -0.121214385], "source_area_m2": 0.020317216547317253, "source_faces": 23, "view": "+z"}
{"after": 546, "before": 771, "decision": "split", "index": 23, "plane": [0, 0.159796065], "source_area_m2": 0.02498290178126341, "source_faces": 32, "view": "+z"}
{"after": 741, "before": 771, "decision": "split", "index": 23, "plane": [2, 0.583803935], "source_area_m2": 0.016376662315859762, "source_faces": 11, "view": "+z"}
{"after": 693, "before": 771, "decision": "add", "index": 23, "source_area_m2": 0.017476675102974893, "source_faces": 12, "view": "+z"}
{"after": 397, "before": 693, "decision": "split", "index": 24, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667216, "source_faces": 63, "view": "+z"}
{"after": 326, "before": 693, "decision": "split", "index": 24, "plane": [0, 0.01929084], "source_area_m2": 0.045300118328580656, "source_faces": 47, "view": "+z"}
{"after": 673, "before": 693, "decision": "split", "index": 24, "plane": [1, 0.166359795], "source_area_m2": 0.017232998466205032, "source_faces": 5, "view": "+z"}
{"after": 683, "before": 693, "decision": "add", "index": 24, "source_area_m2": 0.002966023801328592, "source_faces": 2, "view": "+z"}
{"after": 387, "before": 683, "decision": "split", "index": 25, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667216, "source_faces": 63, "view": "+z"}
{"after": 316, "before": 683, "decision": "split", "index": 25, "plane": [0, 0.01929084], "source_area_m2": 0.045300118328580656, "source_faces": 47, "view": "+z"}
{"after": 663, "before": 683, "decision": "split", "index": 25, "plane": [1, 0.166359795], "source_area_m2": 0.017232998466205025, "source_faces": 5, "view": "+z"}
{"after": 463, "before": 683, "decision": "split", "index": 25, "plane": [1, -0.917227175], "source_area_m2": 0.03998016800553252, "source_faces": 55, "view": "+z"}
{"after": 607, "before": 683, "decision": "split", "index": 25, "plane": [1, -0.612621515], "source_area_m2": 0.023673516771139633, "source_faces": 14, "view": "+z"}
{"after": 541, "before": 683, "decision": "split", "index": 25, "plane": [0, -0.121214385], "source_area_m2": 0.020317216547317253, "source_faces": 23, "view": "+z"}
{"after": 458, "before": 683, "decision": "split", "index": 25, "plane": [0, 0.159796065], "source_area_m2": 0.02498290178126341, "source_faces": 32, "view": "+z"}
{"after": 681, "before": 683, "decision": "add", "index": 25, "source_area_m2": 0.007450793113497636, "source_faces": 2, "view": "+z"}
{"after": 385, "before": 681, "decision": "split", "index": 26, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667216, "source_faces": 63, "view": "+z"}
{"after": 314, "before": 681, "decision": "split", "index": 26, "plane": [0, 0.01929084], "source_area_m2": 0.04530011832858067, "source_faces": 47, "view": "+z"}
{"after": 663, "before": 681, "decision": "add", "index": 26, "source_area_m2": 0.009625903384746195, "source_faces": 3, "view": "+z"}
{"after": 367, "before": 663, "decision": "split", "index": 27, "plane": [1, -0.764924345], "source_area_m2": 0.06365368477667216, "source_faces": 63, "view": "+z"}
{"after": 296, "before": 663, "decision": "split", "index": 27, "plane": [0, 0.01929084], "source_area_m2": 0.04530011832858066, "source_faces": 47, "view": "+z"}
{"after": 443, "before": 663, "decision": "split", "index": 27, "plane": [1, -0.917227175], "source_area_m2": 0.03998016800553252, "source_faces": 55, "view": "+z"}
{"after": 587, "before": 663, "decision": "split", "index": 27, "plane": [1, -0.612621515], "source_area_m2": 0.02367351677113963, "source_faces": 14, "view": "+z"}
{"after": 521, "before": 663, "decision": "split", "index": 27, "plane": [0, -0.121214385], "source_area_m2": 0.02031721654731725, "source_faces": 23, "view": "+z"}
{"after": 438, "before": 663, "decision": "split", "index": 27, "plane": [0, 0.159796065], "source_area_m2": 0.02498290178126341, "source_faces": 32, "view": "+z"}
{"after": 526, "before": 663, "decision": "split", "index": 27, "plane": [2, 0.58962727], "source_area_m2": 0.025187904979275286, "source_faces": 43, "view": "+z"}
{"after": 580, "before": 663, "decision": "split", "index": 27, "plane": [2, 0.5844499], "source_area_m2": 0.014792263026257232, "source_faces": 20, "view": "+z"}
{"after": 632, "before": 663, "decision": "add", "index": 27, "source_area_m2": 0.007500481357925685, "source_faces": 9, "view": "+z"}
{"after": 265, "before": 632, "decision": "split", "index": 28, "plane": [0, 0.01929084], "source_area_m2": 0.045300118328580656, "source_faces": 47, "view": "+z"}
{"after": 412, "before": 632, "decision": "split", "index": 28, "plane": [1, -0.90522095], "source_area_m2": 0.04131352864688323, "source_faces": 53, "view": "+z"}
{"after": 587, "before": 632, "decision": "add", "index": 28, "source_area_m2": 0.0160773297275017, "source_faces": 6, "view": "+z"}
{"after": 220, "before": 587, "decision": "split", "index": 29, "plane": [0, 0.01929084], "source_area_m2": 0.04530011832858066, "source_faces": 47, "view": "+z"}
{"after": 367, "before": 587, "decision": "split", "index": 29, "plane": [1, -0.90522095], "source_area_m2": 0.04131352864688323, "source_faces": 53, "view": "+z"}
{"after": 445, "before": 587, "decision": "split", "index": 29, "plane": [0, -0.121214385], "source_area_m2": 0.02031721654731725, "source_faces": 23, "view": "+z"}
{"after": 362, "before": 587, "decision": "split", "index": 29, "plane": [0, 0.159796065], "source_area_m2": 0.02498290178126341, "source_faces": 32, "view": "+z"}
{"after": 444, "before": 587, "decision": "split", "index": 29, "plane": [2, 0.58962727], "source_area_m2": 0.026166466691196516, "source_faces": 43, "view": "+z"}
{"after": 510, "before": 587, "decision": "split", "index": 29, "plane": [2, 0.5844499], "source_area_m2": 0.01514706195568672, "source_faces": 18, "view": "+z"}
{"after": 531, "before": 587, "decision": "add", "index": 29, "source_area_m2": 0.008888741489453983, "source_faces": 11, "view": "+z"}
{"after": 311, "before": 531, "decision": "split", "index": 30, "plane": [1, -0.90522095], "source_area_m2": 0.04131352864688323, "source_faces": 53, "view": "+z"}
{"after": 220, "before": 531, "decision": "split", "index": 30, "plane": [0, 0.06663408500000001], "source_area_m2": 0.03806800674810072, "source_faces": 40, "view": "+z"}
{"after": 388, "before": 531, "decision": "split", "index": 30, "plane": [2, 0.58962727], "source_area_m2": 0.026166466691196516, "source_faces": 43, "view": "+z"}
{"after": 454, "before": 531, "decision": "split", "index": 30, "plane": [2, 0.5844499], "source_area_m2": 0.01514706195568672, "source_faces": 18, "view": "+z"}
{"after": 409, "before": 531, "decision": "add", "index": 30, "source_area_m2": 0.01694071113076176, "source_faces": 20, "view": "+z"}
{"after": 189, "before": 409, "decision": "split", "index": 31, "plane": [1, -0.90522095], "source_area_m2": 0.04131352864688323, "source_faces": 53, "view": "+z"}
{"after": 220, "before": 409, "decision": "split", "index": 31, "plane": [0, 0.17194805500000002], "source_area_m2": 0.023006043596935418, "source_faces": 26, "view": "+z"}
{"after": 266, "before": 409, "decision": "split", "index": 31, "plane": [2, 0.58962727], "source_area_m2": 0.026166466691196516, "source_faces": 43, "view": "+z"}
{"after": 332, "before": 409, "decision": "split", "index": 31, "plane": [2, 0.5844499], "source_area_m2": 0.01514706195568672, "source_faces": 18, "view": "+z"}
{"after": 312, "before": 409, "decision": "add", "index": 31, "source_area_m2": 0.012049271365564584, "source_faces": 19, "view": "+z"}
{"after": 92, "before": 312, "decision": "split", "index": 32, "plane": [1, -0.90522095], "source_area_m2": 0.04131352864688323, "source_faces": 53, "view": "+z"}
{"after": 220, "before": 312, "decision": "add", "index": 32, "source_area_m2": 0.012720532520617117, "source_faces": 15, "view": "+z"}
{"after": 0, "before": 220, "decision": "split", "index": 33, "plane": [1, -0.90522095], "source_area_m2": 0.04131352864688323, "source_faces": 53, "view": "+z"}
{"after": 77, "before": 220, "decision": "split", "index": 33, "plane": [2, 0.58962727], "source_area_m2": 0.026166466691196516, "source_faces": 43, "view": "+z"}
{"after": 143, "before": 220, "decision": "split", "index": 33, "plane": [2, 0.5844499], "source_area_m2": 0.01514706195568672, "source_faces": 18, "view": "+z"}
{"after": 205, "before": 220, "decision": "split", "index": 33, "plane": [1, -0.9825884609105872], "source_area_m2": 0.005676836085493142, "source_faces": 4, "view": "+z"}
{"after": 80, "before": 220, "decision": "add", "index": 33, "source_area_m2": 0.020489630605703368, "source_faces": 45, "view": "+z"}
{"after": 3, "before": 80, "decision": "split", "index": 34, "plane": [2, 0.5844499], "source_area_m2": 0.016157020349751874, "source_faces": 16, "view": "+z"}
{"after": 78, "before": 80, "decision": "split", "index": 34, "plane": [2, 0.54361558], "source_area_m2": 0.005627171234071152, "source_faces": 2, "view": "+z"}
{"after": 79, "before": 80, "decision": "add", "index": 34, "source_area_m2": 0.0007794148547623362, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 79, "decision": "split", "index": 35, "plane": [2, 0.5844499], "source_area_m2": 0.016157020349751874, "source_faces": 16, "view": "+z"}
{"after": 77, "before": 79, "decision": "split", "index": 35, "plane": [2, 0.54361558], "source_area_m2": 0.005627171234071152, "source_faces": 2, "view": "+z"}
{"after": 74, "before": 79, "decision": "add", "index": 35, "source_area_m2": 0.0019253910133010964, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 74, "decision": "split", "index": 36, "plane": [1, -0.8293048399999999], "source_area_m2": 0.013459875266365903, "source_faces": 15, "view": "+z"}
{"after": 72, "before": 74, "decision": "split", "index": 36, "plane": [2, 0.54361558], "source_area_m2": 0.005627171234071152, "source_faces": 2, "view": "+z"}
{"after": 26, "before": 74, "decision": "add", "index": 36, "source_area_m2": 0.007186062604566868, "source_faces": 14, "view": "+z"}
{"after": 2, "before": 26, "decision": "split", "index": 37, "plane": [1, -0.790009495], "source_area_m2": 0.007062844787229532, "source_faces": 7, "view": "+z"}
{"after": 24, "before": 26, "decision": "split", "index": 37, "plane": [2, 0.54361558], "source_area_m2": 0.005627171234071152, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 26, "decision": "add", "index": 37, "source_area_m2": 0.003953286096645687, "source_faces": 9, "view": "+z"}
{"after": 7, "before": 9, "decision": "split", "index": 38, "plane": [2, 0.54361558], "source_area_m2": 0.005627171234071152, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 9, "decision": "add", "index": 38, "source_area_m2": 0.0021054216561404524, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.54361558], "source_area_m2": 0.005627171234071152, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.514159145], "source_area_m2": 0.002814137125688779, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.5730720149999999], "source_area_m2": 0.002813034108382374, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [1, -0.9416836467559174], "source_area_m2": 0.0014031340115516775, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [1, -0.9416741703343142], "source_area_m2": 0.0014110031141371022, "source_faces": 5, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [1, -0.941664693912711], "source_area_m2": 0.0014114143637714376, "source_faces": 5, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [1, -0.941655215], "source_area_m2": 0.0014016197446109356, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.49950877663784515], "source_area_m2": 0.0006997996821589746, "source_faces": 5, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 0.0007033343293927032, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.5288873625], "source_area_m2": 0.0007055162407245359, "source_faces": 7, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 0.0007054868734125664, "source_faces": 4, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.5583437975], "source_area_m2": 0.0007057211192054785, "source_faces": 7, "view": "+z"}
{"after": 2, "before": 2, "decision": "no_gain", "index": 39, "source_area_m2": 0.0007056932445659591, "source_faces": 8, "view": "+z"}
{"after": 0, "before": 2, "decision": "split", "index": 39, "plane": [2, 0.5876937799999999], "source_area_m2": 0.000698356212215429, "source_faces": 3, "view": "+z"}
{"before": 2, "decision": "degenerate", "index": 39, "source_area_m2": 0.0007032635323955055, "source_faces": 5, "view": "+z"}
{"after": 1, "before": 2, "decision": "add", "index": 39, "source_area_m2": 0.00034898637629511846, "source_faces": 5, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [2, 0.5437713399999999], "source_area_m2": 0.0028063900562619996, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [2, 0.514392785], "source_area_m2": 0.000704148981264211, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [2, 0.573149895], "source_area_m2": 0.0021022410749977913, "source_faces": 2, "view": "+z"}
{"after": 1, "before": 1, "decision": "no_gain", "index": 40, "source_area_m2": 0.0001760372453160528, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [2, 0.5290820624999999], "source_area_m2": 0.0005281117359481583, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [1, -0.9476442318683308], "source_area_m2": 0.0008801862265802671, "source_faces": 3, "view": "+z"}
{"before": 1, "decision": "degenerate", "index": 40, "source_area_m2": 0.001222054848417525, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [1, -0.9566277534341654], "source_area_m2": 0.00022004655664506473, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [1, -0.9536332462455539], "source_area_m2": 0.00030806517930309315, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 1, "decision": "split", "index": 40, "plane": [2, 0.5584606175], "source_area_m2": 0.0005281066843199941, "source_faces": 4, "view": "+z"}
{"after": 1, "before": 1, "decision": "no_gain", "index": 40, "source_area_m2": 0.000352079542260273, "source_faces": 5, "view": "+z"}
{"after": 1, "before": 1, "decision": "no_gain", "index": 40, "source_area_m2": 0.00013202667107999714, "source_faces": 4, "view": "+z"}
{"before": 1, "decision": "degenerate", "index": 40, "source_area_m2": 8.80198855650676e-05, "source_faces": 5, "view": "+z"}
{"before": 1, "decision": "degenerate", "index": 40, "source_area_m2": 0.00017603598240901108, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 1, "decision": "add", "index": 40, "source_area_m2": 0.00013202919689408204, "source_faces": 4, "view": "+z"}
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4vy14v`. Separate package, not an alias.
