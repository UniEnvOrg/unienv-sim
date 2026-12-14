# ABO B07PBZ3VDS: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 5 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 2.9463228 of 2.9463228 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +x late 129.79 cm² (8.186%), -x late 128.99 cm² (8.135%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 706, "before": 817, "decision": "add", "index": 5, "source_area_m2": 0.03489249199386467, "source_faces": 55, "view": "+x"}
{"after": 626, "before": 706, "decision": "add", "index": 6, "source_area_m2": 0.030517686781360128, "source_faces": 40, "view": "+x"}
{"after": 584, "before": 626, "decision": "add", "index": 7, "source_area_m2": 0.012759312308151971, "source_faces": 16, "view": "+x"}
{"after": 561, "before": 584, "decision": "add", "index": 8, "source_area_m2": 0.008944052375086253, "source_faces": 12, "view": "+x"}
{"after": 538, "before": 561, "decision": "add", "index": 9, "source_area_m2": 0.008941466844356769, "source_faces": 12, "view": "+x"}
{"after": 481, "before": 538, "decision": "add", "index": 10, "source_area_m2": 0.006762432563923454, "source_faces": 22, "view": "+x"}
{"after": 463, "before": 481, "decision": "add", "index": 11, "source_area_m2": 0.003925642336018937, "source_faces": 14, "view": "+x"}
{"after": 453, "before": 463, "decision": "add", "index": 12, "source_area_m2": 0.0038900700613474348, "source_faces": 5, "view": "+x"}
{"after": 437, "before": 453, "decision": "add", "index": 13, "source_area_m2": 0.0035800301519365867, "source_faces": 6, "view": "+x"}
{"after": 421, "before": 437, "decision": "add", "index": 14, "source_area_m2": 0.003566265536225269, "source_faces": 6, "view": "+x"}
{"after": 412, "before": 421, "decision": "add", "index": 15, "source_area_m2": 0.0034417738434877436, "source_faces": 4, "view": "+x"}
{"after": 386, "before": 412, "decision": "add", "index": 16, "source_area_m2": 0.0033236178520770596, "source_faces": 11, "view": "+x"}
{"after": 376, "before": 386, "decision": "add", "index": 17, "source_area_m2": 0.00330876187640525, "source_faces": 8, "view": "+x"}
{"after": 366, "before": 376, "decision": "add", "index": 18, "source_area_m2": 0.0030673172425348533, "source_faces": 5, "view": "+x"}
{"after": 356, "before": 366, "decision": "add", "index": 19, "source_area_m2": 0.0030673152993214376, "source_faces": 5, "view": "+x"}
{"after": 349, "before": 356, "decision": "split", "index": 20, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 349, "before": 356, "decision": "split", "index": 20, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 351, "before": 356, "decision": "add", "index": 20, "source_area_m2": 0.0023317115593857363, "source_faces": 4, "view": "+x"}
{"after": 344, "before": 351, "decision": "split", "index": 21, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 344, "before": 351, "decision": "split", "index": 21, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 338, "before": 351, "decision": "add", "index": 21, "source_area_m2": 0.0019105663254823677, "source_faces": 8, "view": "+x"}
{"after": 331, "before": 338, "decision": "split", "index": 22, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 331, "before": 338, "decision": "split", "index": 22, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 325, "before": 338, "decision": "add", "index": 22, "source_area_m2": 0.0019097744062162689, "source_faces": 8, "view": "+x"}
{"after": 318, "before": 325, "decision": "split", "index": 23, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 318, "before": 325, "decision": "split", "index": 23, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 320, "before": 325, "decision": "add", "index": 23, "source_area_m2": 0.0016496614480038365, "source_faces": 3, "view": "+x"}
{"after": 313, "before": 320, "decision": "split", "index": 24, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 313, "before": 320, "decision": "split", "index": 24, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 315, "before": 320, "decision": "add", "index": 24, "source_area_m2": 0.0016496598720926407, "source_faces": 3, "view": "+x"}
{"after": 308, "before": 315, "decision": "split", "index": 25, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 308, "before": 315, "decision": "split", "index": 25, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 307, "before": 315, "decision": "add", "index": 25, "source_area_m2": 0.0015745109348124738, "source_faces": 2, "view": "+x"}
{"after": 300, "before": 307, "decision": "split", "index": 26, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 300, "before": 307, "decision": "split", "index": 26, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 299, "before": 307, "decision": "add", "index": 26, "source_area_m2": 0.001574510720966739, "source_faces": 2, "view": "+x"}
{"after": 292, "before": 299, "decision": "split", "index": 27, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 292, "before": 299, "decision": "split", "index": 27, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 297, "before": 299, "decision": "add", "index": 27, "source_area_m2": 0.0012721416636397131, "source_faces": 2, "view": "+x"}
{"after": 290, "before": 297, "decision": "split", "index": 28, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 290, "before": 297, "decision": "split", "index": 28, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 251, "before": 297, "decision": "add", "index": 28, "source_area_m2": 0.0011811288592698114, "source_faces": 22, "view": "+x"}
{"after": 244, "before": 251, "decision": "split", "index": 29, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 244, "before": 251, "decision": "split", "index": 29, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 247, "before": 251, "decision": "add", "index": 29, "source_area_m2": 0.001167077782124233, "source_faces": 2, "view": "+x"}
{"after": 240, "before": 247, "decision": "split", "index": 30, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 240, "before": 247, "decision": "split", "index": 30, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 246, "before": 247, "decision": "add", "index": 30, "source_area_m2": 0.0010487209059820862, "source_faces": 1, "view": "+x"}
{"after": 239, "before": 246, "decision": "split", "index": 31, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 239, "before": 246, "decision": "split", "index": 31, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 242, "before": 246, "decision": "split", "index": 31, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 242, "before": 246, "decision": "split", "index": 31, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 243, "before": 246, "decision": "add", "index": 31, "source_area_m2": 0.001035477922596376, "source_faces": 1, "view": "+x"}
{"after": 239, "before": 243, "decision": "split", "index": 32, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 236, "before": 243, "decision": "split", "index": 32, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 239, "before": 243, "decision": "split", "index": 32, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 239, "before": 243, "decision": "split", "index": 32, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 240, "before": 243, "decision": "add", "index": 32, "source_area_m2": 0.001035476464606923, "source_faces": 1, "view": "+x"}
{"after": 236, "before": 240, "decision": "split", "index": 33, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 236, "before": 240, "decision": "split", "index": 33, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 236, "before": 240, "decision": "split", "index": 33, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 236, "before": 240, "decision": "split", "index": 33, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 196, "before": 240, "decision": "add", "index": 33, "source_area_m2": 0.0010024154273412752, "source_faces": 20, "view": "+x"}
{"after": 192, "before": 196, "decision": "split", "index": 34, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 192, "before": 196, "decision": "split", "index": 34, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 192, "before": 196, "decision": "split", "index": 34, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 192, "before": 196, "decision": "split", "index": 34, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 193, "before": 196, "decision": "add", "index": 34, "source_area_m2": 0.001001707434012371, "source_faces": 2, "view": "+x"}
{"after": 189, "before": 193, "decision": "split", "index": 35, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 189, "before": 193, "decision": "split", "index": 35, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 189, "before": 193, "decision": "split", "index": 35, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 189, "before": 193, "decision": "split", "index": 35, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 191, "before": 193, "decision": "add", "index": 35, "source_area_m2": 0.0009631099515758912, "source_faces": 2, "view": "+x"}
{"after": 187, "before": 191, "decision": "split", "index": 36, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 187, "before": 191, "decision": "split", "index": 36, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 187, "before": 191, "decision": "split", "index": 36, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 187, "before": 191, "decision": "split", "index": 36, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 188, "before": 191, "decision": "add", "index": 36, "source_area_m2": 0.0008577369508661285, "source_faces": 2, "view": "+x"}
{"after": 184, "before": 188, "decision": "split", "index": 37, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 184, "before": 188, "decision": "split", "index": 37, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 184, "before": 188, "decision": "split", "index": 37, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 184, "before": 188, "decision": "split", "index": 37, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 184, "before": 188, "decision": "add", "index": 37, "source_area_m2": 0.0008555828302773136, "source_faces": 2, "view": "+x"}
{"after": 180, "before": 184, "decision": "split", "index": 38, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 180, "before": 184, "decision": "split", "index": 38, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 180, "before": 184, "decision": "split", "index": 38, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 180, "before": 184, "decision": "split", "index": 38, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 182, "before": 184, "decision": "add", "index": 38, "source_area_m2": 0.0008222606986738976, "source_faces": 2, "view": "+x"}
{"after": 178, "before": 182, "decision": "split", "index": 39, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 178, "before": 182, "decision": "split", "index": 39, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 178, "before": 182, "decision": "split", "index": 39, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 178, "before": 182, "decision": "split", "index": 39, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 180, "before": 182, "decision": "add", "index": 39, "source_area_m2": 0.0008071576682627344, "source_faces": 2, "view": "+x"}
{"after": 176, "before": 180, "decision": "split", "index": 40, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 176, "before": 180, "decision": "split", "index": 40, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 176, "before": 180, "decision": "split", "index": 40, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 176, "before": 180, "decision": "split", "index": 40, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 179, "before": 180, "decision": "add", "index": 40, "source_area_m2": 0.0007414998185511484, "source_faces": 1, "view": "+x"}
{"after": 175, "before": 179, "decision": "split", "index": 41, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 175, "before": 179, "decision": "split", "index": 41, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 175, "before": 179, "decision": "split", "index": 41, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 175, "before": 179, "decision": "split", "index": 41, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 178, "before": 179, "decision": "add", "index": 41, "source_area_m2": 0.0007368389224524013, "source_faces": 1, "view": "+x"}
{"after": 174, "before": 178, "decision": "split", "index": 42, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 174, "before": 178, "decision": "split", "index": 42, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 174, "before": 178, "decision": "split", "index": 42, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 174, "before": 178, "decision": "split", "index": 42, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 176, "before": 178, "decision": "split", "index": 42, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 176, "before": 178, "decision": "split", "index": 42, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 176, "before": 178, "decision": "add", "index": 42, "source_area_m2": 0.000698617422513059, "source_faces": 2, "view": "+x"}
{"after": 172, "before": 176, "decision": "split", "index": 43, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 172, "before": 176, "decision": "split", "index": 43, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 172, "before": 176, "decision": "split", "index": 43, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 172, "before": 176, "decision": "split", "index": 43, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 174, "before": 176, "decision": "split", "index": 43, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 174, "before": 176, "decision": "split", "index": 43, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 174, "before": 176, "decision": "add", "index": 43, "source_area_m2": 0.0006986159067278873, "source_faces": 2, "view": "+x"}
{"after": 170, "before": 174, "decision": "split", "index": 44, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 170, "before": 174, "decision": "split", "index": 44, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 170, "before": 174, "decision": "split", "index": 44, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 170, "before": 174, "decision": "split", "index": 44, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 172, "before": 174, "decision": "split", "index": 44, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 172, "before": 174, "decision": "split", "index": 44, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 164, "before": 174, "decision": "add", "index": 44, "source_area_m2": 0.0006881365546368871, "source_faces": 6, "view": "+x"}
{"after": 160, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 160, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 160, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 160, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 162, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 162, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 162, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 162, "before": 164, "decision": "split", "index": 45, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 163, "before": 164, "decision": "add", "index": 45, "source_area_m2": 0.0006281871177016582, "source_faces": 1, "view": "+x"}
{"after": 159, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 159, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 159, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 159, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 161, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 161, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 161, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 161, "before": 163, "decision": "split", "index": 46, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 161, "before": 163, "decision": "add", "index": 46, "source_area_m2": 0.000626719776532817, "source_faces": 2, "view": "+x"}
{"after": 157, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 157, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 157, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 157, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 159, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 159, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 159, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 159, "before": 161, "decision": "split", "index": 47, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 160, "before": 161, "decision": "add", "index": 47, "source_area_m2": 0.0006251282313502855, "source_faces": 1, "view": "+x"}
{"after": 156, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 156, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 156, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 156, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 158, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 158, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 158, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 158, "before": 160, "decision": "split", "index": 48, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 159, "before": 160, "decision": "add", "index": 48, "source_area_m2": 0.0006178167842631039, "source_faces": 1, "view": "+x"}
{"after": 155, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 155, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 155, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 155, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 157, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 157, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 157, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 157, "before": 159, "decision": "split", "index": 49, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 155, "before": 159, "decision": "add", "index": 49, "source_area_m2": 0.0006105507306087975, "source_faces": 2, "view": "+x"}
{"after": 151, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 151, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 151, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 151, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 153, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 153, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 153, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 153, "before": 155, "decision": "split", "index": 50, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 153, "before": 155, "decision": "add", "index": 50, "source_area_m2": 0.0005996775905328465, "source_faces": 2, "view": "+x"}
{"after": 149, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 149, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 149, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 149, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 151, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 151, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 151, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 151, "before": 153, "decision": "split", "index": 51, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 151, "before": 153, "decision": "add", "index": 51, "source_area_m2": 0.0005975239335683684, "source_faces": 2, "view": "+x"}
{"after": 147, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 147, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 147, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 147, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 149, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 149, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 149, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 149, "before": 151, "decision": "split", "index": 52, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 150, "before": 151, "decision": "add", "index": 52, "source_area_m2": 0.0005863565068450102, "source_faces": 1, "view": "+x"}
{"after": 146, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 146, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 146, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 146, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 148, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 148, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 148, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 148, "before": 150, "decision": "split", "index": 53, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 147, "before": 150, "decision": "add", "index": 53, "source_area_m2": 0.0005707417090766441, "source_faces": 1, "view": "+x"}
{"after": 143, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 143, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 143, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 143, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 145, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 145, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 145, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 145, "before": 147, "decision": "split", "index": 54, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 146, "before": 147, "decision": "add", "index": 54, "source_area_m2": 0.0005346191454331067, "source_faces": 1, "view": "+x"}
{"after": 142, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 142, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 142, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 142, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 144, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 144, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 144, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 144, "before": 146, "decision": "split", "index": 55, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 145, "before": 146, "decision": "add", "index": 55, "source_area_m2": 0.0005144304419266623, "source_faces": 1, "view": "+x"}
{"after": 141, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 141, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 141, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 141, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 143, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 143, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 143, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 143, "before": 145, "decision": "split", "index": 56, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 144, "before": 145, "decision": "add", "index": 56, "source_area_m2": 0.0005091855085939978, "source_faces": 1, "view": "+x"}
{"after": 140, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 140, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 140, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 140, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 142, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 142, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 142, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 142, "before": 144, "decision": "split", "index": 57, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 142, "before": 144, "decision": "add", "index": 57, "source_area_m2": 0.0004979653383119315, "source_faces": 1, "view": "+x"}
{"after": 138, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 138, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 138, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 138, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 140, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 140, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 140, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 140, "before": 142, "decision": "split", "index": 58, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 141, "before": 142, "decision": "add", "index": 58, "source_area_m2": 0.0004334323315373231, "source_faces": 1, "view": "+x"}
{"after": 137, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 137, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 137, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 137, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 139, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 139, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 139, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 139, "before": 141, "decision": "split", "index": 59, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 124, "before": 141, "decision": "add", "index": 59, "source_area_m2": 0.0004226626065616717, "source_faces": 8, "view": "+x"}
{"after": 120, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 120, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 120, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 120, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 122, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 122, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 122, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 122, "before": 124, "decision": "split", "index": 60, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 123, "before": 124, "decision": "add", "index": 60, "source_area_m2": 0.00041368434728285893, "source_faces": 1, "view": "+x"}
{"after": 119, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.388516915], "source_area_m2": 0.002840353494048632, "source_faces": 3, "view": "+x"}
{"after": 119, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.388516915], "source_area_m2": 0.0028403513943874937, "source_faces": 3, "view": "+x"}
{"after": 119, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 119, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 121, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 121, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 121, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 121, "before": 123, "decision": "split", "index": 61, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 122, "before": 123, "decision": "add", "index": 61, "source_area_m2": 0.0004093242331619725, "source_faces": 1, "view": "+x"}
{"after": 118, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 118, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 118, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 118, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 120, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 120, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 120, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 120, "before": 122, "decision": "split", "index": 62, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 121, "before": 122, "decision": "add", "index": 62, "source_area_m2": 0.00039961846946592314, "source_faces": 1, "view": "+x"}
{"after": 117, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.388516915], "source_area_m2": 0.0028403534940486326, "source_faces": 3, "view": "+x"}
{"after": 117, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.388516915], "source_area_m2": 0.002840351394387494, "source_faces": 3, "view": "+x"}
{"after": 117, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.42587416], "source_area_m2": 0.001042679708291961, "source_faces": 2, "view": "+x"}
{"after": 117, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.425874085], "source_area_m2": 0.0010373288531199077, "source_faces": 2, "view": "+x"}
{"after": 119, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.359165595], "source_area_m2": 0.0007160792569726862, "source_faces": 1, "view": "+x"}
{"after": 119, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.359165595], "source_area_m2": 0.0007119766138048884, "source_faces": 1, "view": "+x"}
{"after": 119, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.32888243], "source_area_m2": 0.0006299510041796509, "source_faces": 1, "view": "+x"}
{"after": 119, "before": 121, "decision": "split", "index": 63, "plane": [0, 0.32888243], "source_area_m2": 0.0006299501204274442, "source_faces": 1, "view": "+x"}
{"after": 120, "before": 121, "decision": "add", "index": 63, "source_area_m2": 0.00039644901989261533, "source_faces": 1, "view": "+x"}
```


## seat-v1/A6 deficit fills; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/9 patches, 0 hulls; skipped 5 without a hit and 66 with d>80 mm. Before {'missing': 5, 'short_cells': 15260, 'max_short_mm': 176.5919, 'phantom_cells': 0, 'max_phantom_mm': 0.5654}; after {'missing': 5, 'short_cells': 15260, 'max_short_mm': 176.5919, 'phantom_cells': 0, 'max_phantom_mm': 0.5654}.

- #1 at [81, 2]: 14557 cells, 2709.901 cm³ deficit, remaining budget, 0 hulls.
- #2 at [270, 28]: 22 cells, 2.253 cm³ deficit, remaining budget, 0 hulls.
- #3 at [278, 119]: 7 cells, 0.977 cm³ deficit, no 3x3, 0 hulls.
- #4 at [280, 117]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #5 at [301, 124]: 9 cells, 10.756 cm³ deficit, no 3x3, 0 hulls.
- #6 at [302, 54]: 36 cells, 4.846 cm³ deficit, remaining budget, 0 hulls.
- #7 at [303, 7]: 3 cells, 0.326 cm³ deficit, no 3x3, 0 hulls.
- #8 at [311, 6]: 556 cells, 259.776 cm³ deficit, remaining budget, 0 hulls.
- #9 at [316, 123]: 3 cells, 0.695 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: budget, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
