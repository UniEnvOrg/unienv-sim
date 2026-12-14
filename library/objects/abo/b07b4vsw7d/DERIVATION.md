# ABO B07B4VSW7D: bed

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

Proxy regions or signed totals exceeding the depth limits: +z late 568.09 cm² (1.579%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1144, "before": 3094, "decision": "split", "index": 48, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2512, "before": 3094, "decision": "split", "index": 48, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2773, "before": 3094, "decision": "add", "index": 48, "source_area_m2": 0.013160462548036007, "source_faces": 71, "view": "+z"}
{"after": 823, "before": 2773, "decision": "split", "index": 49, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2191, "before": 2773, "decision": "split", "index": 49, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2712, "before": 2773, "decision": "split", "index": 49, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2730, "before": 2773, "decision": "add", "index": 49, "source_area_m2": 0.005766255204601264, "source_faces": 8, "view": "+z"}
{"after": 780, "before": 2730, "decision": "split", "index": 50, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2191, "before": 2730, "decision": "split", "index": 50, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2669, "before": 2730, "decision": "split", "index": 50, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2719, "before": 2730, "decision": "add", "index": 50, "source_area_m2": 0.001125455779795794, "source_faces": 2, "view": "+z"}
{"after": 769, "before": 2719, "decision": "split", "index": 51, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2180, "before": 2719, "decision": "split", "index": 51, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943616, "source_faces": 89, "view": "+z"}
{"after": 2658, "before": 2719, "decision": "split", "index": 51, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2702, "before": 2719, "decision": "add", "index": 51, "source_area_m2": 0.0007034570823163459, "source_faces": 6, "view": "+z"}
{"after": 752, "before": 2702, "decision": "split", "index": 52, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2163, "before": 2702, "decision": "split", "index": 52, "plane": [0, 0.30706572], "source_area_m2": 0.047848504989436144, "source_faces": 89, "view": "+z"}
{"after": 2641, "before": 2702, "decision": "split", "index": 52, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886367, "source_faces": 15, "view": "+z"}
{"after": 2683, "before": 2702, "decision": "add", "index": 52, "source_area_m2": 0.0006719409867224978, "source_faces": 6, "view": "+z"}
{"after": 733, "before": 2683, "decision": "split", "index": 53, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2144, "before": 2683, "decision": "split", "index": 53, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2622, "before": 2683, "decision": "split", "index": 53, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886367, "source_faces": 15, "view": "+z"}
{"after": 2673, "before": 2683, "decision": "add", "index": 53, "source_area_m2": 0.0003523606447657069, "source_faces": 1, "view": "+z"}
{"after": 733, "before": 2673, "decision": "split", "index": 54, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11764703280393328, "source_faces": 407, "view": "+z"}
{"after": 2134, "before": 2673, "decision": "split", "index": 54, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2612, "before": 2673, "decision": "split", "index": 54, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2663, "before": 2673, "decision": "add", "index": 54, "source_area_m2": 0.00035121034291096874, "source_faces": 1, "view": "+z"}
{"after": 733, "before": 2663, "decision": "split", "index": 55, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11764703280393327, "source_faces": 407, "view": "+z"}
{"after": 2124, "before": 2663, "decision": "split", "index": 55, "plane": [0, 0.30706572], "source_area_m2": 0.047848504989436144, "source_faces": 89, "view": "+z"}
{"after": 2602, "before": 2663, "decision": "split", "index": 55, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2653, "before": 2663, "decision": "add", "index": 55, "source_area_m2": 0.000349264314883133, "source_faces": 1, "view": "+z"}
{"after": 733, "before": 2653, "decision": "split", "index": 56, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176470328039333, "source_faces": 407, "view": "+z"}
{"after": 2114, "before": 2653, "decision": "split", "index": 56, "plane": [0, 0.30706572], "source_area_m2": 0.047848504989436144, "source_faces": 89, "view": "+z"}
{"after": 2592, "before": 2653, "decision": "split", "index": 56, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2651, "before": 2653, "decision": "split", "index": 56, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2647, "before": 2653, "decision": "add", "index": 56, "source_area_m2": 0.00032492894136753616, "source_faces": 1, "view": "+z"}
{"after": 733, "before": 2647, "decision": "split", "index": 57, "plane": [1, 0.015707344999999758], "source_area_m2": 0.1176016680959371, "source_faces": 406, "view": "+z"}
{"after": 2108, "before": 2647, "decision": "split", "index": 57, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2586, "before": 2647, "decision": "split", "index": 57, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2645, "before": 2647, "decision": "split", "index": 57, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2644, "before": 2647, "decision": "split", "index": 57, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2645, "before": 2647, "decision": "add", "index": 57, "source_area_m2": 0.00016329292474605078, "source_faces": 2, "view": "+z"}
{"after": 731, "before": 2645, "decision": "split", "index": 58, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11760166809593708, "source_faces": 406, "view": "+z"}
{"after": 2106, "before": 2645, "decision": "split", "index": 58, "plane": [0, 0.30706572], "source_area_m2": 0.047848504989436144, "source_faces": 89, "view": "+z"}
{"after": 2584, "before": 2645, "decision": "split", "index": 58, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2643, "before": 2645, "decision": "split", "index": 58, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2642, "before": 2645, "decision": "split", "index": 58, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2642, "before": 2645, "decision": "add", "index": 58, "source_area_m2": 0.00015934902641022444, "source_faces": 1, "view": "+z"}
{"after": 728, "before": 2642, "decision": "split", "index": 59, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11760166809593708, "source_faces": 406, "view": "+z"}
{"after": 2103, "before": 2642, "decision": "split", "index": 59, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2581, "before": 2642, "decision": "split", "index": 59, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2640, "before": 2642, "decision": "split", "index": 59, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2639, "before": 2642, "decision": "split", "index": 59, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2632, "before": 2642, "decision": "add", "index": 59, "source_area_m2": 0.0001524309109211809, "source_faces": 1, "view": "+z"}
{"after": 728, "before": 2632, "decision": "split", "index": 60, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11760166809593708, "source_faces": 406, "view": "+z"}
{"after": 2093, "before": 2632, "decision": "split", "index": 60, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2571, "before": 2632, "decision": "split", "index": 60, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2630, "before": 2632, "decision": "split", "index": 60, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2629, "before": 2632, "decision": "split", "index": 60, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2622, "before": 2632, "decision": "add", "index": 60, "source_area_m2": 0.00015207862554381655, "source_faces": 1, "view": "+z"}
{"after": 728, "before": 2622, "decision": "split", "index": 61, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11760166809593708, "source_faces": 406, "view": "+z"}
{"after": 2083, "before": 2622, "decision": "split", "index": 61, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2561, "before": 2622, "decision": "split", "index": 61, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2620, "before": 2622, "decision": "split", "index": 61, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2619, "before": 2622, "decision": "split", "index": 61, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2611, "before": 2622, "decision": "add", "index": 61, "source_area_m2": 0.00015139470836378688, "source_faces": 1, "view": "+z"}
{"after": 728, "before": 2611, "decision": "split", "index": 62, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11760166809593708, "source_faces": 406, "view": "+z"}
{"after": 2072, "before": 2611, "decision": "split", "index": 62, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2550, "before": 2611, "decision": "split", "index": 62, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2609, "before": 2611, "decision": "split", "index": 62, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2608, "before": 2611, "decision": "split", "index": 62, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2604, "before": 2611, "decision": "add", "index": 62, "source_area_m2": 0.00013718561065466386, "source_faces": 1, "view": "+z"}
{"after": 721, "before": 2604, "decision": "split", "index": 63, "plane": [1, 0.015707344999999758], "source_area_m2": 0.11760166809593708, "source_faces": 406, "view": "+z"}
{"after": 2065, "before": 2604, "decision": "split", "index": 63, "plane": [0, 0.30706572], "source_area_m2": 0.04784850498943615, "source_faces": 89, "view": "+z"}
{"after": 2543, "before": 2604, "decision": "split", "index": 63, "plane": [1, -0.1948012400000001], "source_area_m2": 0.007831702772886365, "source_faces": 15, "view": "+z"}
{"after": 2602, "before": 2604, "decision": "split", "index": 63, "plane": [2, 0.5697049199999996], "source_area_m2": 0.00033935463977397245, "source_faces": 1, "view": "+z"}
{"after": 2601, "before": 2604, "decision": "split", "index": 63, "plane": [1, 0.6777348799999995], "source_area_m2": 0.00022732333753507737, "source_faces": 1, "view": "+z"}
{"after": 2600, "before": 2604, "decision": "split", "index": 63, "plane": [1, -0.6780982299999999], "source_area_m2": 0.00011936130799078801, "source_faces": 1, "view": "+z"}
{"after": 2603, "before": 2604, "decision": "split", "index": 63, "plane": [0, 0.9020994299999996], "source_area_m2": 0.00010152872237091967, "source_faces": 1, "view": "+z"}
{"after": 2601, "before": 2604, "decision": "split", "index": 63, "plane": [1, -0.6798872949999999], "source_area_m2": 8.55206223043019e-05, "source_faces": 1, "view": "+z"}
{"after": 2603, "before": 2604, "decision": "add", "index": 63, "source_area_m2": 7.46378360843099e-05, "source_faces": 1, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
