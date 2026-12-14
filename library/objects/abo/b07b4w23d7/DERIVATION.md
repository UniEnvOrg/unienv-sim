# ABO B07B4W23D7: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 59 (budget 64). Lost through-rays and signed premature hits: 8 → 8. Baseline covered scan area 27.1989216 of 27.2584962 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 668.50 cm² (1.901%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1374, "before": 3748, "decision": "split", "index": 48, "plane": [0, 0.21336009999999986], "source_area_m2": 0.4332601460252888, "source_faces": 377, "view": "+z"}
{"after": 3736, "before": 3748, "decision": "split", "index": 48, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 3746, "before": 3748, "decision": "split", "index": 48, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 2936, "before": 3748, "decision": "add", "index": 48, "source_area_m2": 0.10401483193490733, "source_faces": 64, "view": "+z"}
{"after": 1380, "before": 2936, "decision": "split", "index": 49, "plane": [1, 0.19940142499999963], "source_area_m2": 0.3355281412578024, "source_faces": 322, "view": "+z"}
{"after": 2924, "before": 2936, "decision": "split", "index": 49, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 2934, "before": 2936, "decision": "split", "index": 49, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 2402, "before": 2936, "decision": "split", "index": 49, "plane": [1, -0.09922545250000017], "source_area_m2": 0.08563726461304341, "source_faces": 70, "view": "+z"}
{"after": 1259, "before": 2936, "decision": "add", "index": 49, "source_area_m2": 0.249890876644759, "source_faces": 268, "view": "+z"}
{"after": 721, "before": 1259, "decision": "split", "index": 50, "plane": [1, -0.07306224000000015], "source_area_m2": 0.08754760175706514, "source_faces": 67, "view": "+z"}
{"after": 966, "before": 1259, "decision": "split", "index": 50, "plane": [0, 0.8011486199999995], "source_area_m2": 0.05105051021609528, "source_faces": 57, "view": "+z"}
{"after": 835, "before": 1259, "decision": "split", "index": 50, "plane": [1, 0.5876893299999993], "source_area_m2": 0.04863111642491144, "source_faces": 45, "view": "+z"}
{"after": 1247, "before": 1259, "decision": "split", "index": 50, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 1257, "before": 1259, "decision": "split", "index": 50, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 1004, "before": 1259, "decision": "add", "index": 50, "source_area_m2": 0.039566143614246194, "source_faces": 36, "view": "+z"}
{"after": 721, "before": 1004, "decision": "split", "index": 51, "plane": [1, 0.06621781999999972], "source_area_m2": 0.051335753356630195, "source_faces": 36, "view": "+z"}
{"after": 711, "before": 1004, "decision": "split", "index": 51, "plane": [0, 0.8011486199999995], "source_area_m2": 0.05105051021609528, "source_faces": 57, "view": "+z"}
{"after": 580, "before": 1004, "decision": "split", "index": 51, "plane": [1, 0.5876893299999993], "source_area_m2": 0.04863111642491144, "source_faces": 45, "view": "+z"}
{"after": 992, "before": 1004, "decision": "split", "index": 51, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 1002, "before": 1004, "decision": "split", "index": 51, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 882, "before": 1004, "decision": "add", "index": 51, "source_area_m2": 0.0241397516191495, "source_faces": 21, "view": "+z"}
{"after": 589, "before": 882, "decision": "split", "index": 52, "plane": [0, 0.8011486199999995], "source_area_m2": 0.05105051021609528, "source_faces": 57, "view": "+z"}
{"after": 458, "before": 882, "decision": "split", "index": 52, "plane": [1, 0.5876893299999993], "source_area_m2": 0.04863111642491144, "source_faces": 45, "view": "+z"}
{"after": 721, "before": 882, "decision": "split", "index": 52, "plane": [1, 0.14682601999999967], "source_area_m2": 0.030192553150666563, "source_faces": 22, "view": "+z"}
{"after": 870, "before": 882, "decision": "split", "index": 52, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 880, "before": 882, "decision": "split", "index": 52, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 807, "before": 882, "decision": "add", "index": 52, "source_area_m2": 0.019501368188794894, "source_faces": 17, "view": "+z"}
{"after": 383, "before": 807, "decision": "split", "index": 53, "plane": [1, 0.5876893299999993], "source_area_m2": 0.04863111642491144, "source_faces": 45, "view": "+z"}
{"after": 589, "before": 807, "decision": "add", "index": 53, "source_area_m2": 0.03219352564147902, "source_faces": 46, "view": "+z"}
{"after": 167, "before": 589, "decision": "split", "index": 54, "plane": [1, 0.5876893299999993], "source_area_m2": 0.04863111642491144, "source_faces": 45, "view": "+z"}
{"after": 428, "before": 589, "decision": "split", "index": 54, "plane": [1, 0.14682601999999967], "source_area_m2": 0.030192553150666563, "source_faces": 22, "view": "+z"}
{"after": 577, "before": 589, "decision": "split", "index": 54, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 588, "before": 589, "decision": "split", "index": 54, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 447, "before": 589, "decision": "add", "index": 54, "source_area_m2": 0.020840739581580725, "source_faces": 28, "view": "+z"}
{"after": 286, "before": 447, "decision": "split", "index": 55, "plane": [1, 0.14682601999999967], "source_area_m2": 0.030192553150666563, "source_faces": 22, "view": "+z"}
{"after": 167, "before": 447, "decision": "add", "index": 55, "source_area_m2": 0.028552904633280047, "source_faces": 28, "view": "+z"}
{"after": 6, "before": 167, "decision": "split", "index": 56, "plane": [1, 0.14682601999999967], "source_area_m2": 0.030192553150666563, "source_faces": 22, "view": "+z"}
{"after": 162, "before": 167, "decision": "split", "index": 56, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 166, "before": 167, "decision": "split", "index": 56, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 75, "before": 167, "decision": "add", "index": 56, "source_area_m2": 0.017758126754734208, "source_faces": 17, "view": "+z"}
{"after": 6, "before": 75, "decision": "add", "index": 57, "source_area_m2": 0.017343925047039143, "source_faces": 13, "view": "+z"}
{"after": 1, "before": 6, "decision": "split", "index": 58, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 58, "plane": [2, 0.5079603499999997], "source_area_m2": 0.0011572012021374984, "source_faces": 1, "view": "+z"}
{"after": 1, "before": 6, "decision": "split", "index": 58, "plane": [1, 0.7055040599999994], "source_area_m2": 0.0016292925658540145, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 58, "source_area_m2": 0.0005542101253542225, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 58, "plane": [0, 0.9828008999999993], "source_area_m2": 0.0008673536442037011, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 58, "plane": [2, 0.5231331149999996], "source_area_m2": 0.00028984755793379815, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 58, "source_area_m2": 0.001075303780122896, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 58, "source_area_m2": 0.0005539887857311187, "source_faces": 3, "view": "+z"}
{"before": 6, "decision": "degenerate", "index": 58, "source_area_m2": 0.0005780440110566715, "source_faces": 3, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 58, "source_area_m2": 0.0002893096331470295, "source_faces": 3, "view": "+z"}
{"after": 5, "before": 6, "decision": "split", "index": 58, "plane": [0, 0.9732968631155965], "source_area_m2": 0.00021738566845034673, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 6, "decision": "add", "index": 58, "source_area_m2": 7.246188948345188e-05, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 5, "decision": "split", "index": 59, "plane": [2, 0.5121419249999997], "source_area_m2": 0.0021835026912082373, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 5, "decision": "split", "index": 59, "plane": [1, 0.7055040599999994], "source_area_m2": 0.0016292925658540145, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 59, "source_area_m2": 0.0005542101253542225, "source_faces": 1, "view": "+z"}
{"after": 5, "before": 5, "decision": "no_gain", "index": 59, "source_area_m2": 0.001075303780122896, "source_faces": 3, "view": "+z"}
{"before": 5, "decision": "degenerate", "index": 59, "source_area_m2": 0.0005539887857311187, "source_faces": 3, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 8 residual horizontal events. Final proxy: 59 convex pieces. No motion or articulation claimed.
