# ABO B075X5HBD4: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 25 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.5777327 of 1.5778097 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +y late 174.32 cm² (8.139%), +x late 138.08 cm² (7.531%), -y late 130.62 cm² (6.098%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1033, "before": 1097, "decision": "split", "index": 25, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 1043, "before": 1097, "decision": "add", "index": 25, "source_area_m2": 0.002286922835078569, "source_faces": 33, "view": "+y"}
{"after": 979, "before": 1043, "decision": "split", "index": 26, "plane": [0, -0.012606639999999995], "source_area_m2": 0.002509110267171409, "source_faces": 39, "view": "+y"}
{"after": 994, "before": 1043, "decision": "add", "index": 26, "source_area_m2": 0.002049437545662878, "source_faces": 30, "view": "+y"}
{"after": 930, "before": 994, "decision": "split", "index": 27, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 963, "before": 994, "decision": "add", "index": 27, "source_area_m2": 0.0011843286935934313, "source_faces": 19, "view": "+y"}
{"after": 899, "before": 963, "decision": "split", "index": 28, "plane": [0, -0.012606639999999995], "source_area_m2": 0.002509110267171409, "source_faces": 39, "view": "+y"}
{"after": 943, "before": 963, "decision": "add", "index": 28, "source_area_m2": 0.0009291770638009073, "source_faces": 14, "view": "+y"}
{"after": 879, "before": 943, "decision": "split", "index": 29, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 923, "before": 943, "decision": "add", "index": 29, "source_area_m2": 0.0008319937039710057, "source_faces": 12, "view": "+y"}
{"after": 859, "before": 923, "decision": "split", "index": 30, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 901, "before": 923, "decision": "add", "index": 30, "source_area_m2": 0.0007916873150889517, "source_faces": 12, "view": "+y"}
{"after": 837, "before": 901, "decision": "split", "index": 31, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 882, "before": 901, "decision": "split", "index": 31, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 886, "before": 901, "decision": "add", "index": 31, "source_area_m2": 0.0006522111409390907, "source_faces": 10, "view": "+y"}
{"after": 822, "before": 886, "decision": "split", "index": 32, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 867, "before": 886, "decision": "split", "index": 32, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 869, "before": 886, "decision": "split", "index": 32, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 874, "before": 886, "decision": "add", "index": 32, "source_area_m2": 0.0005140592259299127, "source_faces": 8, "view": "+y"}
{"after": 810, "before": 874, "decision": "split", "index": 33, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 855, "before": 874, "decision": "split", "index": 33, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 857, "before": 874, "decision": "split", "index": 33, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 861, "before": 874, "decision": "add", "index": 33, "source_area_m2": 0.0004839990552147894, "source_faces": 7, "view": "+y"}
{"after": 797, "before": 861, "decision": "split", "index": 34, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 842, "before": 861, "decision": "split", "index": 34, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 844, "before": 861, "decision": "split", "index": 34, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 848, "before": 861, "decision": "split", "index": 34, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 848, "before": 861, "decision": "split", "index": 34, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 851, "before": 861, "decision": "add", "index": 34, "source_area_m2": 0.0004055153343184418, "source_faces": 6, "view": "+y"}
{"after": 787, "before": 851, "decision": "split", "index": 35, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 832, "before": 851, "decision": "split", "index": 35, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 834, "before": 851, "decision": "split", "index": 35, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 838, "before": 851, "decision": "split", "index": 35, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 838, "before": 851, "decision": "split", "index": 35, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066567, "source_faces": 7, "view": "+y"}
{"after": 841, "before": 851, "decision": "add", "index": 35, "source_area_m2": 0.0004043089628127113, "source_faces": 6, "view": "+y"}
{"after": 777, "before": 841, "decision": "split", "index": 36, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 822, "before": 841, "decision": "split", "index": 36, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 824, "before": 841, "decision": "split", "index": 36, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 828, "before": 841, "decision": "split", "index": 36, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 828, "before": 841, "decision": "split", "index": 36, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 829, "before": 841, "decision": "split", "index": 36, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 831, "before": 841, "decision": "add", "index": 36, "source_area_m2": 0.00033999631546938707, "source_faces": 5, "view": "+y"}
{"after": 767, "before": 831, "decision": "split", "index": 37, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 812, "before": 831, "decision": "split", "index": 37, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 814, "before": 831, "decision": "split", "index": 37, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 818, "before": 831, "decision": "split", "index": 37, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 818, "before": 831, "decision": "split", "index": 37, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 819, "before": 831, "decision": "split", "index": 37, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 821, "before": 831, "decision": "add", "index": 37, "source_area_m2": 0.00033572950892579083, "source_faces": 5, "view": "+y"}
{"after": 757, "before": 821, "decision": "split", "index": 38, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 802, "before": 821, "decision": "split", "index": 38, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 804, "before": 821, "decision": "split", "index": 38, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 808, "before": 821, "decision": "split", "index": 38, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 808, "before": 821, "decision": "split", "index": 38, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 809, "before": 821, "decision": "split", "index": 38, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 812, "before": 821, "decision": "split", "index": 38, "plane": [0, -0.127266115], "source_area_m2": 0.00032459940269828635, "source_faces": 5, "view": "+y"}
{"after": 813, "before": 821, "decision": "split", "index": 38, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 813, "before": 821, "decision": "add", "index": 38, "source_area_m2": 0.0002718597281894425, "source_faces": 6, "view": "+y"}
{"after": 749, "before": 813, "decision": "split", "index": 39, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 794, "before": 813, "decision": "split", "index": 39, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 796, "before": 813, "decision": "split", "index": 39, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 800, "before": 813, "decision": "split", "index": 39, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 800, "before": 813, "decision": "split", "index": 39, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 801, "before": 813, "decision": "split", "index": 39, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 804, "before": 813, "decision": "split", "index": 39, "plane": [0, -0.127266115], "source_area_m2": 0.0003245994026982863, "source_faces": 5, "view": "+y"}
{"after": 805, "before": 813, "decision": "split", "index": 39, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 807, "before": 813, "decision": "add", "index": 39, "source_area_m2": 0.00026922176362244657, "source_faces": 5, "view": "+y"}
{"after": 743, "before": 807, "decision": "split", "index": 40, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 788, "before": 807, "decision": "split", "index": 40, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 790, "before": 807, "decision": "split", "index": 40, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 794, "before": 807, "decision": "split", "index": 40, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 794, "before": 807, "decision": "split", "index": 40, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 795, "before": 807, "decision": "split", "index": 40, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 798, "before": 807, "decision": "split", "index": 40, "plane": [0, -0.127266115], "source_area_m2": 0.00032459940269828635, "source_faces": 5, "view": "+y"}
{"after": 799, "before": 807, "decision": "split", "index": 40, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 802, "before": 807, "decision": "add", "index": 40, "source_area_m2": 0.000242587822063017, "source_faces": 4, "view": "+y"}
{"after": 738, "before": 802, "decision": "split", "index": 41, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 783, "before": 802, "decision": "split", "index": 41, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 785, "before": 802, "decision": "split", "index": 41, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 789, "before": 802, "decision": "split", "index": 41, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 789, "before": 802, "decision": "split", "index": 41, "plane": [0, 0.089093315], "source_area_m2": 0.00041865090490665667, "source_faces": 7, "view": "+y"}
{"after": 790, "before": 802, "decision": "split", "index": 41, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 793, "before": 802, "decision": "split", "index": 41, "plane": [0, -0.127266115], "source_area_m2": 0.00032459940269828635, "source_faces": 5, "view": "+y"}
{"after": 794, "before": 802, "decision": "split", "index": 41, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 797, "before": 802, "decision": "add", "index": 41, "source_area_m2": 0.0002364896892459767, "source_faces": 4, "view": "+y"}
{"after": 733, "before": 797, "decision": "split", "index": 42, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 778, "before": 797, "decision": "split", "index": 42, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 780, "before": 797, "decision": "split", "index": 42, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 784, "before": 797, "decision": "split", "index": 42, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 784, "before": 797, "decision": "split", "index": 42, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 785, "before": 797, "decision": "split", "index": 42, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 788, "before": 797, "decision": "split", "index": 42, "plane": [0, -0.127266115], "source_area_m2": 0.00032459940269828635, "source_faces": 5, "view": "+y"}
{"after": 789, "before": 797, "decision": "split", "index": 42, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 788, "before": 797, "decision": "add", "index": 42, "source_area_m2": 0.00023440906878882643, "source_faces": 4, "view": "+y"}
{"after": 724, "before": 788, "decision": "split", "index": 43, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 769, "before": 788, "decision": "split", "index": 43, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 771, "before": 788, "decision": "split", "index": 43, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 775, "before": 788, "decision": "split", "index": 43, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 775, "before": 788, "decision": "split", "index": 43, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 776, "before": 788, "decision": "split", "index": 43, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 779, "before": 788, "decision": "split", "index": 43, "plane": [0, -0.127266115], "source_area_m2": 0.0003245994026982863, "source_faces": 5, "view": "+y"}
{"after": 780, "before": 788, "decision": "split", "index": 43, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 781, "before": 788, "decision": "add", "index": 43, "source_area_m2": 0.0002326457321212909, "source_faces": 4, "view": "+y"}
{"after": 717, "before": 781, "decision": "split", "index": 44, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 762, "before": 781, "decision": "split", "index": 44, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 764, "before": 781, "decision": "split", "index": 44, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 768, "before": 781, "decision": "split", "index": 44, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 768, "before": 781, "decision": "split", "index": 44, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 769, "before": 781, "decision": "split", "index": 44, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 772, "before": 781, "decision": "split", "index": 44, "plane": [0, -0.127266115], "source_area_m2": 0.0003245994026982863, "source_faces": 5, "view": "+y"}
{"after": 773, "before": 781, "decision": "split", "index": 44, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 774, "before": 781, "decision": "add", "index": 44, "source_area_m2": 0.00021061629912475134, "source_faces": 3, "view": "+y"}
{"after": 710, "before": 774, "decision": "split", "index": 45, "plane": [0, -0.012606639999999995], "source_area_m2": 0.00250911026717141, "source_faces": 39, "view": "+y"}
{"after": 755, "before": 774, "decision": "split", "index": 45, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 757, "before": 774, "decision": "split", "index": 45, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 761, "before": 774, "decision": "split", "index": 45, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 761, "before": 774, "decision": "split", "index": 45, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 762, "before": 774, "decision": "split", "index": 45, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 765, "before": 774, "decision": "split", "index": 45, "plane": [0, -0.127266115], "source_area_m2": 0.00032459940269828635, "source_faces": 5, "view": "+y"}
{"after": 766, "before": 774, "decision": "split", "index": 45, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 768, "before": 774, "decision": "split", "index": 45, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 767, "before": 774, "decision": "split", "index": 45, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 768, "before": 774, "decision": "split", "index": 45, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 770, "before": 774, "decision": "add", "index": 45, "source_area_m2": 0.00019578420037356416, "source_faces": 3, "view": "+y"}
{"after": 706, "before": 770, "decision": "split", "index": 46, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 751, "before": 770, "decision": "split", "index": 46, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 753, "before": 770, "decision": "split", "index": 46, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 757, "before": 770, "decision": "split", "index": 46, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 757, "before": 770, "decision": "split", "index": 46, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 758, "before": 770, "decision": "split", "index": 46, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 761, "before": 770, "decision": "split", "index": 46, "plane": [0, -0.127266115], "source_area_m2": 0.0003245994026982863, "source_faces": 5, "view": "+y"}
{"after": 762, "before": 770, "decision": "split", "index": 46, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 764, "before": 770, "decision": "split", "index": 46, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 763, "before": 770, "decision": "split", "index": 46, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 764, "before": 770, "decision": "split", "index": 46, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 767, "before": 770, "decision": "add", "index": 46, "source_area_m2": 0.00019555644570203, "source_faces": 3, "view": "+y"}
{"after": 703, "before": 767, "decision": "split", "index": 47, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 748, "before": 767, "decision": "split", "index": 47, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 750, "before": 767, "decision": "split", "index": 47, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 754, "before": 767, "decision": "split", "index": 47, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 754, "before": 767, "decision": "split", "index": 47, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 755, "before": 767, "decision": "split", "index": 47, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 758, "before": 767, "decision": "split", "index": 47, "plane": [0, -0.127266115], "source_area_m2": 0.0003245994026982863, "source_faces": 5, "view": "+y"}
{"after": 759, "before": 767, "decision": "split", "index": 47, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 761, "before": 767, "decision": "split", "index": 47, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 760, "before": 767, "decision": "split", "index": 47, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 761, "before": 767, "decision": "split", "index": 47, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 760, "before": 767, "decision": "add", "index": 47, "source_area_m2": 0.00019275715283699008, "source_faces": 3, "view": "+y"}
{"after": 696, "before": 760, "decision": "split", "index": 48, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 741, "before": 760, "decision": "split", "index": 48, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 743, "before": 760, "decision": "split", "index": 48, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 747, "before": 760, "decision": "split", "index": 48, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 747, "before": 760, "decision": "split", "index": 48, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 748, "before": 760, "decision": "split", "index": 48, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 751, "before": 760, "decision": "split", "index": 48, "plane": [0, -0.127266115], "source_area_m2": 0.00032459940269828635, "source_faces": 5, "view": "+y"}
{"after": 752, "before": 760, "decision": "split", "index": 48, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 754, "before": 760, "decision": "split", "index": 48, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 753, "before": 760, "decision": "split", "index": 48, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 754, "before": 760, "decision": "split", "index": 48, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 755, "before": 760, "decision": "add", "index": 48, "source_area_m2": 0.0001901951257090798, "source_faces": 3, "view": "+y"}
{"after": 691, "before": 755, "decision": "split", "index": 49, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 736, "before": 755, "decision": "split", "index": 49, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 738, "before": 755, "decision": "split", "index": 49, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 742, "before": 755, "decision": "split", "index": 49, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 742, "before": 755, "decision": "split", "index": 49, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 743, "before": 755, "decision": "split", "index": 49, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 747, "before": 755, "decision": "split", "index": 49, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 748, "before": 755, "decision": "split", "index": 49, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 749, "before": 755, "decision": "split", "index": 49, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 748, "before": 755, "decision": "split", "index": 49, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 749, "before": 755, "decision": "split", "index": 49, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 750, "before": 755, "decision": "add", "index": 49, "source_area_m2": 0.00018803783687485734, "source_faces": 4, "view": "+y"}
{"after": 686, "before": 750, "decision": "split", "index": 50, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 731, "before": 750, "decision": "split", "index": 50, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 733, "before": 750, "decision": "split", "index": 50, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 737, "before": 750, "decision": "split", "index": 50, "plane": [0, -0.14496805], "source_area_m2": 0.0004714628223063425, "source_faces": 7, "view": "+y"}
{"after": 737, "before": 750, "decision": "split", "index": 50, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 738, "before": 750, "decision": "split", "index": 50, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 742, "before": 750, "decision": "split", "index": 50, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 743, "before": 750, "decision": "split", "index": 50, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 744, "before": 750, "decision": "split", "index": 50, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 743, "before": 750, "decision": "split", "index": 50, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 744, "before": 750, "decision": "split", "index": 50, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 747, "before": 750, "decision": "add", "index": 50, "source_area_m2": 0.00018563660684676764, "source_faces": 3, "view": "+y"}
{"after": 683, "before": 747, "decision": "split", "index": 51, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 728, "before": 747, "decision": "split", "index": 51, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 730, "before": 747, "decision": "split", "index": 51, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 734, "before": 747, "decision": "split", "index": 51, "plane": [0, -0.14496805], "source_area_m2": 0.0004714628223063425, "source_faces": 7, "view": "+y"}
{"after": 734, "before": 747, "decision": "split", "index": 51, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 735, "before": 747, "decision": "split", "index": 51, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 739, "before": 747, "decision": "split", "index": 51, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 740, "before": 747, "decision": "split", "index": 51, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 741, "before": 747, "decision": "split", "index": 51, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 740, "before": 747, "decision": "split", "index": 51, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 741, "before": 747, "decision": "split", "index": 51, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 741, "before": 747, "decision": "add", "index": 51, "source_area_m2": 0.00018304056457452725, "source_faces": 5, "view": "+y"}
{"after": 677, "before": 741, "decision": "split", "index": 52, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 722, "before": 741, "decision": "split", "index": 52, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 724, "before": 741, "decision": "split", "index": 52, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 728, "before": 741, "decision": "split", "index": 52, "plane": [0, -0.14496805], "source_area_m2": 0.0004714628223063424, "source_faces": 7, "view": "+y"}
{"after": 728, "before": 741, "decision": "split", "index": 52, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 729, "before": 741, "decision": "split", "index": 52, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 733, "before": 741, "decision": "split", "index": 52, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 734, "before": 741, "decision": "split", "index": 52, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 735, "before": 741, "decision": "split", "index": 52, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 734, "before": 741, "decision": "split", "index": 52, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 735, "before": 741, "decision": "split", "index": 52, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 734, "before": 741, "decision": "add", "index": 52, "source_area_m2": 0.00017791056156730864, "source_faces": 7, "view": "+y"}
{"after": 670, "before": 734, "decision": "split", "index": 53, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 715, "before": 734, "decision": "split", "index": 53, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 717, "before": 734, "decision": "split", "index": 53, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 721, "before": 734, "decision": "split", "index": 53, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 721, "before": 734, "decision": "split", "index": 53, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066567, "source_faces": 7, "view": "+y"}
{"after": 722, "before": 734, "decision": "split", "index": 53, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 726, "before": 734, "decision": "split", "index": 53, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 727, "before": 734, "decision": "split", "index": 53, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 728, "before": 734, "decision": "split", "index": 53, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 727, "before": 734, "decision": "split", "index": 53, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 728, "before": 734, "decision": "split", "index": 53, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 729, "before": 734, "decision": "add", "index": 53, "source_area_m2": 0.00017612159613620112, "source_faces": 3, "view": "+y"}
{"after": 665, "before": 729, "decision": "split", "index": 54, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 710, "before": 729, "decision": "split", "index": 54, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849812, "source_faces": 10, "view": "+y"}
{"after": 712, "before": 729, "decision": "split", "index": 54, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 716, "before": 729, "decision": "split", "index": 54, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 716, "before": 729, "decision": "split", "index": 54, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 717, "before": 729, "decision": "split", "index": 54, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 721, "before": 729, "decision": "split", "index": 54, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 722, "before": 729, "decision": "split", "index": 54, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 723, "before": 729, "decision": "split", "index": 54, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 722, "before": 729, "decision": "split", "index": 54, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 723, "before": 729, "decision": "split", "index": 54, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 723, "before": 729, "decision": "add", "index": 54, "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 659, "before": 723, "decision": "split", "index": 55, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 704, "before": 723, "decision": "split", "index": 55, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 706, "before": 723, "decision": "split", "index": 55, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 710, "before": 723, "decision": "split", "index": 55, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 710, "before": 723, "decision": "split", "index": 55, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 711, "before": 723, "decision": "split", "index": 55, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 715, "before": 723, "decision": "split", "index": 55, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 716, "before": 723, "decision": "split", "index": 55, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 717, "before": 723, "decision": "split", "index": 55, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 716, "before": 723, "decision": "split", "index": 55, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 717, "before": 723, "decision": "split", "index": 55, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 716, "before": 723, "decision": "add", "index": 55, "source_area_m2": 0.0001586916023437731, "source_faces": 5, "view": "+y"}
{"after": 652, "before": 716, "decision": "split", "index": 56, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 697, "before": 716, "decision": "split", "index": 56, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 699, "before": 716, "decision": "split", "index": 56, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 703, "before": 716, "decision": "split", "index": 56, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 703, "before": 716, "decision": "split", "index": 56, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 704, "before": 716, "decision": "split", "index": 56, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 708, "before": 716, "decision": "split", "index": 56, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 709, "before": 716, "decision": "split", "index": 56, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 710, "before": 716, "decision": "split", "index": 56, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 709, "before": 716, "decision": "split", "index": 56, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 710, "before": 716, "decision": "split", "index": 56, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 712, "before": 716, "decision": "add", "index": 56, "source_area_m2": 0.00014096017842950056, "source_faces": 2, "view": "+y"}
{"after": 648, "before": 712, "decision": "split", "index": 57, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 693, "before": 712, "decision": "split", "index": 57, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 695, "before": 712, "decision": "split", "index": 57, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363224, "source_faces": 8, "view": "+y"}
{"after": 699, "before": 712, "decision": "split", "index": 57, "plane": [0, -0.14496805], "source_area_m2": 0.0004714628223063424, "source_faces": 7, "view": "+y"}
{"after": 699, "before": 712, "decision": "split", "index": 57, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 700, "before": 712, "decision": "split", "index": 57, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 704, "before": 712, "decision": "split", "index": 57, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 705, "before": 712, "decision": "split", "index": 57, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 706, "before": 712, "decision": "split", "index": 57, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 705, "before": 712, "decision": "split", "index": 57, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 706, "before": 712, "decision": "split", "index": 57, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 709, "before": 712, "decision": "add", "index": 57, "source_area_m2": 0.00013654566281285022, "source_faces": 2, "view": "+y"}
{"after": 645, "before": 709, "decision": "split", "index": 58, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 690, "before": 709, "decision": "split", "index": 58, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 692, "before": 709, "decision": "split", "index": 58, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 696, "before": 709, "decision": "split", "index": 58, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 696, "before": 709, "decision": "split", "index": 58, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 697, "before": 709, "decision": "split", "index": 58, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 701, "before": 709, "decision": "split", "index": 58, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 702, "before": 709, "decision": "split", "index": 58, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 703, "before": 709, "decision": "split", "index": 58, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 702, "before": 709, "decision": "split", "index": 58, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 703, "before": 709, "decision": "split", "index": 58, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 705, "before": 709, "decision": "add", "index": 58, "source_area_m2": 0.00013327085052832586, "source_faces": 4, "view": "+y"}
{"after": 641, "before": 705, "decision": "split", "index": 59, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 686, "before": 705, "decision": "split", "index": 59, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 688, "before": 705, "decision": "split", "index": 59, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 692, "before": 705, "decision": "split", "index": 59, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 692, "before": 705, "decision": "split", "index": 59, "plane": [0, 0.089093315], "source_area_m2": 0.00041865090490665667, "source_faces": 7, "view": "+y"}
{"after": 693, "before": 705, "decision": "split", "index": 59, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 697, "before": 705, "decision": "split", "index": 59, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 698, "before": 705, "decision": "split", "index": 59, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 699, "before": 705, "decision": "split", "index": 59, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 698, "before": 705, "decision": "split", "index": 59, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 699, "before": 705, "decision": "split", "index": 59, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 702, "before": 705, "decision": "add", "index": 59, "source_area_m2": 0.00013019031906997414, "source_faces": 2, "view": "+y"}
{"after": 638, "before": 702, "decision": "split", "index": 60, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714097, "source_faces": 39, "view": "+y"}
{"after": 683, "before": 702, "decision": "split", "index": 60, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849815, "source_faces": 10, "view": "+y"}
{"after": 685, "before": 702, "decision": "split", "index": 60, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 689, "before": 702, "decision": "split", "index": 60, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634256, "source_faces": 7, "view": "+y"}
{"after": 689, "before": 702, "decision": "split", "index": 60, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 690, "before": 702, "decision": "split", "index": 60, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 694, "before": 702, "decision": "split", "index": 60, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 695, "before": 702, "decision": "split", "index": 60, "plane": [0, -0.12085379499999999], "source_area_m2": 0.00026055979784133244, "source_faces": 4, "view": "+y"}
{"after": 696, "before": 702, "decision": "split", "index": 60, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 695, "before": 702, "decision": "split", "index": 60, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 696, "before": 702, "decision": "split", "index": 60, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 699, "before": 702, "decision": "add", "index": 60, "source_area_m2": 0.00012860780607294535, "source_faces": 2, "view": "+y"}
{"after": 635, "before": 699, "decision": "split", "index": 61, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 680, "before": 699, "decision": "split", "index": 61, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 682, "before": 699, "decision": "split", "index": 61, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 686, "before": 699, "decision": "split", "index": 61, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 686, "before": 699, "decision": "split", "index": 61, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 687, "before": 699, "decision": "split", "index": 61, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 691, "before": 699, "decision": "split", "index": 61, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 692, "before": 699, "decision": "split", "index": 61, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 693, "before": 699, "decision": "split", "index": 61, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 692, "before": 699, "decision": "split", "index": 61, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 693, "before": 699, "decision": "split", "index": 61, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 696, "before": 699, "decision": "add", "index": 61, "source_area_m2": 0.00012763255627854485, "source_faces": 2, "view": "+y"}
{"after": 632, "before": 696, "decision": "split", "index": 62, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 677, "before": 696, "decision": "split", "index": 62, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 679, "before": 696, "decision": "split", "index": 62, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 683, "before": 696, "decision": "split", "index": 62, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 683, "before": 696, "decision": "split", "index": 62, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066568, "source_faces": 7, "view": "+y"}
{"after": 684, "before": 696, "decision": "split", "index": 62, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 688, "before": 696, "decision": "split", "index": 62, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 689, "before": 696, "decision": "split", "index": 62, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 690, "before": 696, "decision": "split", "index": 62, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 689, "before": 696, "decision": "split", "index": 62, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 690, "before": 696, "decision": "split", "index": 62, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 693, "before": 696, "decision": "add", "index": 62, "source_area_m2": 0.0001266337644088226, "source_faces": 3, "view": "+y"}
{"after": 629, "before": 693, "decision": "split", "index": 63, "plane": [0, -0.012606639999999995], "source_area_m2": 0.0025091102671714093, "source_faces": 39, "view": "+y"}
{"after": 674, "before": 693, "decision": "split", "index": 63, "plane": [0, -0.07959933], "source_area_m2": 0.0006953526590849814, "source_faces": 10, "view": "+y"}
{"after": 676, "before": 693, "decision": "split", "index": 63, "plane": [0, -0.06046098], "source_area_m2": 0.0005363664526363223, "source_faces": 8, "view": "+y"}
{"after": 680, "before": 693, "decision": "split", "index": 63, "plane": [0, -0.14496805], "source_area_m2": 0.00047146282230634245, "source_faces": 7, "view": "+y"}
{"after": 680, "before": 693, "decision": "split", "index": 63, "plane": [0, 0.089093315], "source_area_m2": 0.0004186509049066567, "source_faces": 7, "view": "+y"}
{"after": 681, "before": 693, "decision": "split", "index": 63, "plane": [0, 0.02558538], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 685, "before": 693, "decision": "split", "index": 63, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 686, "before": 693, "decision": "split", "index": 63, "plane": [0, -0.12085379499999999], "source_area_m2": 0.0002605597978413324, "source_faces": 4, "view": "+y"}
{"after": 687, "before": 693, "decision": "split", "index": 63, "plane": [0, 0.090767585], "source_area_m2": 0.00020284004830159978, "source_faces": 3, "view": "+y"}
{"after": 686, "before": 693, "decision": "split", "index": 63, "plane": [0, 0.039110145], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 687, "before": 693, "decision": "split", "index": 63, "plane": [0, -0.153100665], "source_area_m2": 0.00019820715772874748, "source_faces": 3, "view": "+y"}
{"after": 690, "before": 693, "decision": "add", "index": 63, "source_area_m2": 0.00012637246348239914, "source_faces": 2, "view": "+y"}
```


## seat-v1/A6 deficit fills; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/6 patches, 0 hulls; skipped 104 without a hit and 33 with d>80 mm. Before {'missing': 104, 'short_cells': 10732, 'max_short_mm': 182.1933, 'phantom_cells': 0, 'max_phantom_mm': 0.3315}; after {'missing': 104, 'short_cells': 10732, 'max_short_mm': 182.1933, 'phantom_cells': 0, 'max_phantom_mm': 0.3315}.

- #1 at [37, 2]: 10653 cells, 2379.837 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [110, 108]: 1 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #3 at [133, 116]: 39 cells, 10.320 cm³ deficit, remaining budget, 0 hulls.
- #4 at [142, 119]: 1 cells, 0.152 cm³ deficit, no 3x3, 0 hulls.
- #5 at [143, 116]: 4 cells, 1.683 cm³ deficit, no 3x3, 0 hulls.
- #6 at [144, 114]: 1 cells, 0.682 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: budget, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
