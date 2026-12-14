# ABO B07B5127YK: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 26.8047737 of 26.8047737 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 664.85 cm² (1.876%), +z late 480.38 cm² (1.356%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1061, "before": 3687, "decision": "split", "index": 48, "plane": [0, 0.21071520499999988], "source_area_m2": 0.49869709722176925, "source_faces": 406, "view": "+z"}
{"after": 3686, "before": 3687, "decision": "split", "index": 48, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 3686, "before": 3687, "decision": "add", "index": 48, "source_area_m2": 0.0004080882903557158, "source_faces": 1, "view": "+z"}
{"after": 1060, "before": 3686, "decision": "split", "index": 49, "plane": [0, 0.21071520499999988], "source_area_m2": 0.49869709722176925, "source_faces": 406, "view": "+z"}
{"after": 3685, "before": 3686, "decision": "split", "index": 49, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 3685, "before": 3686, "decision": "add", "index": 49, "source_area_m2": 0.00029479222241226866, "source_faces": 1, "view": "+z"}
{"after": 1059, "before": 3685, "decision": "split", "index": 50, "plane": [0, 0.21071520499999988], "source_area_m2": 0.49869709722176925, "source_faces": 406, "view": "+z"}
{"after": 3684, "before": 3685, "decision": "split", "index": 50, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 2883, "before": 3685, "decision": "split", "index": 50, "plane": [0, -0.2034894949999999], "source_area_m2": 0.15299821887199702, "source_faces": 87, "view": "+z"}
{"after": 1501, "before": 3685, "decision": "split", "index": 50, "plane": [1, 0.20007679999999964], "source_area_m2": 0.3456988783497722, "source_faces": 339, "view": "+z"}
{"after": 3685, "before": 3685, "decision": "no_gain", "index": 50, "source_area_m2": 0.0007606171866415145, "source_faces": 1, "view": "+z"}
{"after": 3684, "before": 3685, "decision": "split", "index": 50, "plane": [2, 0.5123051575987926], "source_area_m2": 0.0022494887900181655, "source_faces": 2, "view": "+z"}
{"after": 3395, "before": 3685, "decision": "split", "index": 50, "plane": [0, -0.4105918449999997], "source_area_m2": 0.06821601109800554, "source_faces": 39, "view": "+z"}
{"after": 3173, "before": 3685, "decision": "split", "index": 50, "plane": [0, 0.003612854999999993], "source_area_m2": 0.08478220777399151, "source_faces": 64, "view": "+z"}
{"after": 3165, "before": 3685, "decision": "split", "index": 50, "plane": [1, -0.09888732000000018], "source_area_m2": 0.07588489911814589, "source_faces": 63, "view": "+z"}
{"after": 1769, "before": 3685, "decision": "add", "index": 50, "source_area_m2": 0.2698139792316263, "source_faces": 290, "view": "+z"}
{"after": 967, "before": 1769, "decision": "split", "index": 51, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1248, "before": 1769, "decision": "split", "index": 51, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1462, "before": 1769, "decision": "split", "index": 51, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700561, "source_faces": 67, "view": "+z"}
{"after": 1669, "before": 1769, "decision": "add", "index": 51, "source_area_m2": 0.013870398475445314, "source_faces": 11, "view": "+z"}
{"after": 867, "before": 1669, "decision": "split", "index": 52, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1148, "before": 1669, "decision": "split", "index": 52, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1362, "before": 1669, "decision": "split", "index": 52, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700561, "source_faces": 67, "view": "+z"}
{"after": 1668, "before": 1669, "decision": "split", "index": 52, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1664, "before": 1669, "decision": "add", "index": 52, "source_area_m2": 0.0028630970166682204, "source_faces": 2, "view": "+z"}
{"after": 862, "before": 1664, "decision": "split", "index": 53, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1143, "before": 1664, "decision": "split", "index": 53, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1357, "before": 1664, "decision": "split", "index": 53, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700563, "source_faces": 67, "view": "+z"}
{"after": 1663, "before": 1664, "decision": "split", "index": 53, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1650, "before": 1664, "decision": "add", "index": 53, "source_area_m2": 0.0016001482490069193, "source_faces": 1, "view": "+z"}
{"after": 848, "before": 1650, "decision": "split", "index": 54, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1129, "before": 1650, "decision": "split", "index": 54, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1343, "before": 1650, "decision": "split", "index": 54, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700561, "source_faces": 67, "view": "+z"}
{"after": 1649, "before": 1650, "decision": "split", "index": 54, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1639, "before": 1650, "decision": "add", "index": 54, "source_area_m2": 0.0013567922137480007, "source_faces": 1, "view": "+z"}
{"after": 837, "before": 1639, "decision": "split", "index": 55, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1118, "before": 1639, "decision": "split", "index": 55, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1332, "before": 1639, "decision": "split", "index": 55, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700563, "source_faces": 67, "view": "+z"}
{"after": 1638, "before": 1639, "decision": "split", "index": 55, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1636, "before": 1639, "decision": "split", "index": 55, "plane": [2, 0.5698231199999997], "source_area_m2": 0.0008156800877505515, "source_faces": 1, "view": "+z"}
{"after": 1636, "before": 1639, "decision": "add", "index": 55, "source_area_m2": 0.0004889961297522339, "source_faces": 1, "view": "+z"}
{"after": 834, "before": 1636, "decision": "split", "index": 56, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1115, "before": 1636, "decision": "split", "index": 56, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1329, "before": 1636, "decision": "split", "index": 56, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700561, "source_faces": 67, "view": "+z"}
{"after": 1635, "before": 1636, "decision": "split", "index": 56, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1633, "before": 1636, "decision": "split", "index": 56, "plane": [2, 0.5698231199999997], "source_area_m2": 0.0008156800877505515, "source_faces": 1, "view": "+z"}
{"after": 1634, "before": 1636, "decision": "add", "index": 56, "source_area_m2": 0.0002959475619506141, "source_faces": 1, "view": "+z"}
{"after": 832, "before": 1634, "decision": "split", "index": 57, "plane": [0, -0.1832378799999999], "source_area_m2": 0.1578586348673944, "source_faces": 80, "view": "+z"}
{"after": 1113, "before": 1634, "decision": "split", "index": 57, "plane": [1, -0.07306135000000015], "source_area_m2": 0.07765992493611872, "source_faces": 61, "view": "+z"}
{"after": 1327, "before": 1634, "decision": "split", "index": 57, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700561, "source_faces": 67, "view": "+z"}
{"after": 1633, "before": 1634, "decision": "split", "index": 57, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1631, "before": 1634, "decision": "split", "index": 57, "plane": [2, 0.5698231199999997], "source_area_m2": 0.0008156800877505515, "source_faces": 1, "view": "+z"}
{"after": 1324, "before": 1634, "decision": "split", "index": 57, "plane": [0, -0.4004660374999997], "source_area_m2": 0.0721854710189165, "source_faces": 47, "view": "+z"}
{"after": 1142, "before": 1634, "decision": "split", "index": 57, "plane": [0, 0.0339902775], "source_area_m2": 0.0856731638484779, "source_faces": 49, "view": "+z"}
{"after": 1390, "before": 1634, "decision": "split", "index": 57, "plane": [1, -0.235456395], "source_area_m2": 0.03721590870013586, "source_faces": 35, "view": "+z"}
{"after": 1357, "before": 1634, "decision": "add", "index": 57, "source_area_m2": 0.04044401623598287, "source_faces": 34, "view": "+z"}
{"after": 555, "before": 1357, "decision": "split", "index": 58, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 1050, "before": 1357, "decision": "split", "index": 58, "plane": [0, 0.7476014449999996], "source_area_m2": 0.06297157506700561, "source_faces": 67, "view": "+z"}
{"after": 1113, "before": 1357, "decision": "split", "index": 58, "plane": [1, -0.23199362500000004], "source_area_m2": 0.03797412592165454, "source_faces": 33, "view": "+z"}
{"after": 1356, "before": 1357, "decision": "split", "index": 58, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1354, "before": 1357, "decision": "split", "index": 58, "plane": [2, 0.5698231199999997], "source_area_m2": 0.0008156800877505515, "source_faces": 1, "view": "+z"}
{"after": 1047, "before": 1357, "decision": "split", "index": 58, "plane": [0, -0.4004660374999997], "source_area_m2": 0.0721854710189165, "source_faces": 47, "view": "+z"}
{"after": 865, "before": 1357, "decision": "split", "index": 58, "plane": [0, 0.0339902775], "source_area_m2": 0.0856731638484779, "source_faces": 49, "view": "+z"}
{"after": 1255, "before": 1357, "decision": "split", "index": 58, "plane": [0, 0.6112241999999996], "source_area_m2": 0.02796716050736376, "source_faces": 21, "view": "+z"}
{"after": 1152, "before": 1357, "decision": "add", "index": 58, "source_area_m2": 0.03500441455964185, "source_faces": 54, "view": "+z"}
{"after": 350, "before": 1152, "decision": "split", "index": 59, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 908, "before": 1152, "decision": "split", "index": 59, "plane": [1, -0.23199362500000004], "source_area_m2": 0.03797412592165454, "source_faces": 33, "view": "+z"}
{"after": 1050, "before": 1152, "decision": "split", "index": 59, "plane": [0, 0.6201557799999995], "source_area_m2": 0.02831443388481479, "source_faces": 18, "view": "+z"}
{"after": 1151, "before": 1152, "decision": "split", "index": 59, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 1149, "before": 1152, "decision": "split", "index": 59, "plane": [2, 0.5698231199999997], "source_area_m2": 0.0008156800877505515, "source_faces": 1, "view": "+z"}
{"after": 842, "before": 1152, "decision": "split", "index": 59, "plane": [0, -0.4004660374999997], "source_area_m2": 0.0721854710189165, "source_faces": 47, "view": "+z"}
{"after": 660, "before": 1152, "decision": "split", "index": 59, "plane": [0, 0.0339902775], "source_area_m2": 0.0856731638484779, "source_faces": 49, "view": "+z"}
{"after": 1003, "before": 1152, "decision": "add", "index": 59, "source_area_m2": 0.021382807379845745, "source_faces": 25, "view": "+z"}
{"after": 201, "before": 1003, "decision": "split", "index": 60, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 901, "before": 1003, "decision": "split", "index": 60, "plane": [0, 0.6201557799999995], "source_area_m2": 0.02831443388481479, "source_faces": 18, "view": "+z"}
{"after": 915, "before": 1003, "decision": "add", "index": 60, "source_area_m2": 0.016060233125893282, "source_faces": 11, "view": "+z"}
{"after": 113, "before": 915, "decision": "split", "index": 61, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 813, "before": 915, "decision": "split", "index": 61, "plane": [0, 0.6201557799999995], "source_area_m2": 0.02831443388481479, "source_faces": 18, "view": "+z"}
{"after": 914, "before": 915, "decision": "split", "index": 61, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 908, "before": 915, "decision": "add", "index": 61, "source_area_m2": 0.002124987388869461, "source_faces": 3, "view": "+z"}
{"after": 106, "before": 908, "decision": "split", "index": 62, "plane": [0, -0.1832378799999999], "source_area_m2": 0.15785863486739438, "source_faces": 80, "view": "+z"}
{"after": 806, "before": 908, "decision": "split", "index": 62, "plane": [0, 0.6201557799999995], "source_area_m2": 0.02831443388481479, "source_faces": 18, "view": "+z"}
{"after": 907, "before": 908, "decision": "split", "index": 62, "plane": [1, 0.6290305849999994], "source_area_m2": 0.003010105976659679, "source_faces": 1, "view": "+z"}
{"after": 905, "before": 908, "decision": "split", "index": 62, "plane": [2, 0.5698231199999997], "source_area_m2": 0.0008156800877505515, "source_faces": 1, "view": "+z"}
{"after": 598, "before": 908, "decision": "split", "index": 62, "plane": [0, -0.4004660374999997], "source_area_m2": 0.0721854710189165, "source_faces": 47, "view": "+z"}
{"after": 416, "before": 908, "decision": "split", "index": 62, "plane": [0, 0.0339902775], "source_area_m2": 0.0856731638484779, "source_faces": 49, "view": "+z"}
{"after": 862, "before": 908, "decision": "add", "index": 62, "source_area_m2": 0.014313712050635133, "source_faces": 13, "view": "+z"}
{"after": 60, "before": 862, "decision": "split", "index": 63, "plane": [0, -0.1832378799999999], "source_area_m2": 0.1578586348673944, "source_faces": 80, "view": "+z"}
{"after": 806, "before": 862, "decision": "add", "index": 63, "source_area_m2": 0.014269314874112453, "source_faces": 10, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: budget, 4 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
