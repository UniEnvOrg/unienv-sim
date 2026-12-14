# ABO B075X61W96: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 25 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.5434109 of 1.5434878 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +y late 170.03 cm² (7.861%), -y late 139.84 cm² (6.465%), +x late 135.66 cm² (7.595%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1006, "before": 1070, "decision": "split", "index": 25, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 1016, "before": 1070, "decision": "add", "index": 25, "source_area_m2": 0.0022869230935905933, "source_faces": 33, "view": "+y"}
{"after": 952, "before": 1016, "decision": "split", "index": 26, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 967, "before": 1016, "decision": "add", "index": 26, "source_area_m2": 0.00204943760239004, "source_faces": 30, "view": "+y"}
{"after": 903, "before": 967, "decision": "split", "index": 27, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 936, "before": 967, "decision": "add", "index": 27, "source_area_m2": 0.0011843290744492027, "source_faces": 19, "view": "+y"}
{"after": 872, "before": 936, "decision": "split", "index": 28, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353525, "source_faces": 39, "view": "+y"}
{"after": 916, "before": 936, "decision": "add", "index": 28, "source_area_m2": 0.0009291769970049838, "source_faces": 14, "view": "+y"}
{"after": 852, "before": 916, "decision": "split", "index": 29, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353525, "source_faces": 39, "view": "+y"}
{"after": 896, "before": 916, "decision": "add", "index": 29, "source_area_m2": 0.000831993597973845, "source_faces": 12, "view": "+y"}
{"after": 832, "before": 896, "decision": "split", "index": 30, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 874, "before": 896, "decision": "add", "index": 30, "source_area_m2": 0.0007916873580130144, "source_faces": 12, "view": "+y"}
{"after": 810, "before": 874, "decision": "split", "index": 31, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 855, "before": 874, "decision": "split", "index": 31, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 857, "before": 874, "decision": "split", "index": 31, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 862, "before": 874, "decision": "add", "index": 31, "source_area_m2": 0.0005140597371138555, "source_faces": 8, "view": "+y"}
{"after": 798, "before": 862, "decision": "split", "index": 32, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353525, "source_faces": 39, "view": "+y"}
{"after": 843, "before": 862, "decision": "split", "index": 32, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 845, "before": 862, "decision": "split", "index": 32, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 849, "before": 862, "decision": "add", "index": 32, "source_area_m2": 0.00048399905521478943, "source_faces": 7, "view": "+y"}
{"after": 785, "before": 849, "decision": "split", "index": 33, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 830, "before": 849, "decision": "split", "index": 33, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 832, "before": 849, "decision": "split", "index": 33, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 836, "before": 849, "decision": "split", "index": 33, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 839, "before": 849, "decision": "add", "index": 33, "source_area_m2": 0.00045017193774559425, "source_faces": 7, "view": "+y"}
{"after": 775, "before": 839, "decision": "split", "index": 34, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353525, "source_faces": 39, "view": "+y"}
{"after": 820, "before": 839, "decision": "split", "index": 34, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 822, "before": 839, "decision": "split", "index": 34, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 826, "before": 839, "decision": "split", "index": 34, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 826, "before": 839, "decision": "split", "index": 34, "plane": [0, 0.0890933], "source_area_m2": 0.00041865090545200077, "source_faces": 7, "view": "+y"}
{"after": 829, "before": 839, "decision": "add", "index": 34, "source_area_m2": 0.00040551533055829326, "source_faces": 6, "view": "+y"}
{"after": 765, "before": 829, "decision": "split", "index": 35, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353525, "source_faces": 39, "view": "+y"}
{"after": 810, "before": 829, "decision": "split", "index": 35, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 812, "before": 829, "decision": "split", "index": 35, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 816, "before": 829, "decision": "split", "index": 35, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 816, "before": 829, "decision": "split", "index": 35, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 819, "before": 829, "decision": "add", "index": 35, "source_area_m2": 0.0004043089645120245, "source_faces": 6, "view": "+y"}
{"after": 755, "before": 819, "decision": "split", "index": 36, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 800, "before": 819, "decision": "split", "index": 36, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 802, "before": 819, "decision": "split", "index": 36, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 806, "before": 819, "decision": "split", "index": 36, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 806, "before": 819, "decision": "split", "index": 36, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 807, "before": 819, "decision": "split", "index": 36, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 809, "before": 819, "decision": "add", "index": 36, "source_area_m2": 0.0003399963154472252, "source_faces": 5, "view": "+y"}
{"after": 745, "before": 809, "decision": "split", "index": 37, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 790, "before": 809, "decision": "split", "index": 37, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 792, "before": 809, "decision": "split", "index": 37, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 796, "before": 809, "decision": "split", "index": 37, "plane": [0, -0.144968055], "source_area_m2": 0.000471462666727864, "source_faces": 7, "view": "+y"}
{"after": 796, "before": 809, "decision": "split", "index": 37, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 797, "before": 809, "decision": "split", "index": 37, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 799, "before": 809, "decision": "add", "index": 37, "source_area_m2": 0.0003357295623639078, "source_faces": 5, "view": "+y"}
{"after": 735, "before": 799, "decision": "split", "index": 38, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 780, "before": 799, "decision": "split", "index": 38, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 782, "before": 799, "decision": "split", "index": 38, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 786, "before": 799, "decision": "split", "index": 38, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 786, "before": 799, "decision": "split", "index": 38, "plane": [0, 0.0890933], "source_area_m2": 0.00041865090545200077, "source_faces": 7, "view": "+y"}
{"after": 787, "before": 799, "decision": "split", "index": 38, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 790, "before": 799, "decision": "add", "index": 38, "source_area_m2": 0.00032459940098597263, "source_faces": 5, "view": "+y"}
{"after": 726, "before": 790, "decision": "split", "index": 39, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 771, "before": 790, "decision": "split", "index": 39, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 773, "before": 790, "decision": "split", "index": 39, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 777, "before": 790, "decision": "split", "index": 39, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 777, "before": 790, "decision": "split", "index": 39, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 778, "before": 790, "decision": "split", "index": 39, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 782, "before": 790, "decision": "split", "index": 39, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 782, "before": 790, "decision": "add", "index": 39, "source_area_m2": 0.0002718597281894425, "source_faces": 6, "view": "+y"}
{"after": 718, "before": 782, "decision": "split", "index": 40, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 763, "before": 782, "decision": "split", "index": 40, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 765, "before": 782, "decision": "split", "index": 40, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 769, "before": 782, "decision": "split", "index": 40, "plane": [0, -0.144968055], "source_area_m2": 0.00047146266672786413, "source_faces": 7, "view": "+y"}
{"after": 769, "before": 782, "decision": "split", "index": 40, "plane": [0, 0.0890933], "source_area_m2": 0.00041865090545200077, "source_faces": 7, "view": "+y"}
{"after": 770, "before": 782, "decision": "split", "index": 40, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 774, "before": 782, "decision": "split", "index": 40, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 776, "before": 782, "decision": "add", "index": 40, "source_area_m2": 0.0002692214979735762, "source_faces": 5, "view": "+y"}
{"after": 712, "before": 776, "decision": "split", "index": 41, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 757, "before": 776, "decision": "split", "index": 41, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 759, "before": 776, "decision": "split", "index": 41, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 763, "before": 776, "decision": "split", "index": 41, "plane": [0, -0.144968055], "source_area_m2": 0.00047146266672786413, "source_faces": 7, "view": "+y"}
{"after": 763, "before": 776, "decision": "split", "index": 41, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 764, "before": 776, "decision": "split", "index": 41, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 768, "before": 776, "decision": "split", "index": 41, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 771, "before": 776, "decision": "add", "index": 41, "source_area_m2": 0.00024258752645420277, "source_faces": 4, "view": "+y"}
{"after": 707, "before": 771, "decision": "split", "index": 42, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 752, "before": 771, "decision": "split", "index": 42, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 754, "before": 771, "decision": "split", "index": 42, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 758, "before": 771, "decision": "split", "index": 42, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 758, "before": 771, "decision": "split", "index": 42, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 759, "before": 771, "decision": "split", "index": 42, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 763, "before": 771, "decision": "split", "index": 42, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 766, "before": 771, "decision": "add", "index": 42, "source_area_m2": 0.00023648986384040689, "source_faces": 4, "view": "+y"}
{"after": 702, "before": 766, "decision": "split", "index": 43, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 747, "before": 766, "decision": "split", "index": 43, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 749, "before": 766, "decision": "split", "index": 43, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 753, "before": 766, "decision": "split", "index": 43, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 753, "before": 766, "decision": "split", "index": 43, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 754, "before": 766, "decision": "split", "index": 43, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 758, "before": 766, "decision": "split", "index": 43, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 759, "before": 766, "decision": "add", "index": 43, "source_area_m2": 0.00021061624728186448, "source_faces": 3, "view": "+y"}
{"after": 695, "before": 759, "decision": "split", "index": 44, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 740, "before": 759, "decision": "split", "index": 44, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 742, "before": 759, "decision": "split", "index": 44, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 746, "before": 759, "decision": "split", "index": 44, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 746, "before": 759, "decision": "split", "index": 44, "plane": [0, 0.0890933], "source_area_m2": 0.00041865090545200077, "source_faces": 7, "view": "+y"}
{"after": 747, "before": 759, "decision": "split", "index": 44, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 751, "before": 759, "decision": "split", "index": 44, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 753, "before": 759, "decision": "split", "index": 44, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 752, "before": 759, "decision": "split", "index": 44, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 755, "before": 759, "decision": "add", "index": 44, "source_area_m2": 0.00019578404912109983, "source_faces": 3, "view": "+y"}
{"after": 691, "before": 755, "decision": "split", "index": 45, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 736, "before": 755, "decision": "split", "index": 45, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 738, "before": 755, "decision": "split", "index": 45, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 742, "before": 755, "decision": "split", "index": 45, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 742, "before": 755, "decision": "split", "index": 45, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 743, "before": 755, "decision": "split", "index": 45, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 747, "before": 755, "decision": "split", "index": 45, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 749, "before": 755, "decision": "split", "index": 45, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 748, "before": 755, "decision": "split", "index": 45, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 752, "before": 755, "decision": "add", "index": 45, "source_area_m2": 0.00019555632992222788, "source_faces": 3, "view": "+y"}
{"after": 688, "before": 752, "decision": "split", "index": 46, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 733, "before": 752, "decision": "split", "index": 46, "plane": [0, -0.07959933999999999], "source_area_m2": 0.00069535292514797, "source_faces": 10, "view": "+y"}
{"after": 735, "before": 752, "decision": "split", "index": 46, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 739, "before": 752, "decision": "split", "index": 46, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 739, "before": 752, "decision": "split", "index": 46, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 740, "before": 752, "decision": "split", "index": 46, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 744, "before": 752, "decision": "split", "index": 46, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 746, "before": 752, "decision": "split", "index": 46, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 745, "before": 752, "decision": "split", "index": 46, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 745, "before": 752, "decision": "add", "index": 46, "source_area_m2": 0.0001927571548522506, "source_faces": 3, "view": "+y"}
{"after": 681, "before": 745, "decision": "split", "index": 47, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 726, "before": 745, "decision": "split", "index": 47, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 728, "before": 745, "decision": "split", "index": 47, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 732, "before": 745, "decision": "split", "index": 47, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 732, "before": 745, "decision": "split", "index": 47, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 733, "before": 745, "decision": "split", "index": 47, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 737, "before": 745, "decision": "split", "index": 47, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 739, "before": 745, "decision": "split", "index": 47, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 738, "before": 745, "decision": "split", "index": 47, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 740, "before": 745, "decision": "add", "index": 47, "source_area_m2": 0.00018803784320490767, "source_faces": 4, "view": "+y"}
{"after": 676, "before": 740, "decision": "split", "index": 48, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 721, "before": 740, "decision": "split", "index": 48, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 723, "before": 740, "decision": "split", "index": 48, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 727, "before": 740, "decision": "split", "index": 48, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 727, "before": 740, "decision": "split", "index": 48, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 728, "before": 740, "decision": "split", "index": 48, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 732, "before": 740, "decision": "split", "index": 48, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 734, "before": 740, "decision": "split", "index": 48, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 733, "before": 740, "decision": "split", "index": 48, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 737, "before": 740, "decision": "add", "index": 48, "source_area_m2": 0.00018563645255497175, "source_faces": 3, "view": "+y"}
{"after": 673, "before": 737, "decision": "split", "index": 49, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 718, "before": 737, "decision": "split", "index": 49, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 720, "before": 737, "decision": "split", "index": 49, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 724, "before": 737, "decision": "split", "index": 49, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 724, "before": 737, "decision": "split", "index": 49, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 725, "before": 737, "decision": "split", "index": 49, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 729, "before": 737, "decision": "split", "index": 49, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 731, "before": 737, "decision": "split", "index": 49, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 730, "before": 737, "decision": "split", "index": 49, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 731, "before": 737, "decision": "add", "index": 49, "source_area_m2": 0.00018304056457452725, "source_faces": 5, "view": "+y"}
{"after": 667, "before": 731, "decision": "split", "index": 50, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235352, "source_faces": 39, "view": "+y"}
{"after": 712, "before": 731, "decision": "split", "index": 50, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 714, "before": 731, "decision": "split", "index": 50, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 718, "before": 731, "decision": "split", "index": 50, "plane": [0, -0.144968055], "source_area_m2": 0.00047146266672786413, "source_faces": 7, "view": "+y"}
{"after": 718, "before": 731, "decision": "split", "index": 50, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 719, "before": 731, "decision": "split", "index": 50, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 723, "before": 731, "decision": "split", "index": 50, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 725, "before": 731, "decision": "split", "index": 50, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 724, "before": 731, "decision": "split", "index": 50, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 724, "before": 731, "decision": "add", "index": 50, "source_area_m2": 0.00017791056156730864, "source_faces": 7, "view": "+y"}
{"after": 660, "before": 724, "decision": "split", "index": 51, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235351, "source_faces": 39, "view": "+y"}
{"after": 705, "before": 724, "decision": "split", "index": 51, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 707, "before": 724, "decision": "split", "index": 51, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 711, "before": 724, "decision": "split", "index": 51, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 711, "before": 724, "decision": "split", "index": 51, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 712, "before": 724, "decision": "split", "index": 51, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 716, "before": 724, "decision": "split", "index": 51, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 718, "before": 724, "decision": "split", "index": 51, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 717, "before": 724, "decision": "split", "index": 51, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 718, "before": 724, "decision": "split", "index": 51, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 717, "before": 724, "decision": "add", "index": 51, "source_area_m2": 0.0001586916023437731, "source_faces": 5, "view": "+y"}
{"after": 653, "before": 717, "decision": "split", "index": 52, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 698, "before": 717, "decision": "split", "index": 52, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 700, "before": 717, "decision": "split", "index": 52, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 704, "before": 717, "decision": "split", "index": 52, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 704, "before": 717, "decision": "split", "index": 52, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 705, "before": 717, "decision": "split", "index": 52, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 709, "before": 717, "decision": "split", "index": 52, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 711, "before": 717, "decision": "split", "index": 52, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 710, "before": 717, "decision": "split", "index": 52, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 711, "before": 717, "decision": "split", "index": 52, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 713, "before": 717, "decision": "add", "index": 52, "source_area_m2": 0.00014096017842950056, "source_faces": 2, "view": "+y"}
{"after": 649, "before": 713, "decision": "split", "index": 53, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235351, "source_faces": 39, "view": "+y"}
{"after": 694, "before": 713, "decision": "split", "index": 53, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 696, "before": 713, "decision": "split", "index": 53, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 700, "before": 713, "decision": "split", "index": 53, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 700, "before": 713, "decision": "split", "index": 53, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 701, "before": 713, "decision": "split", "index": 53, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 705, "before": 713, "decision": "split", "index": 53, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 707, "before": 713, "decision": "split", "index": 53, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 706, "before": 713, "decision": "split", "index": 53, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 707, "before": 713, "decision": "split", "index": 53, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 710, "before": 713, "decision": "add", "index": 53, "source_area_m2": 0.0001365457057226607, "source_faces": 2, "view": "+y"}
{"after": 646, "before": 710, "decision": "split", "index": 54, "plane": [0, -0.01260664999999999], "source_area_m2": 0.002509110268235351, "source_faces": 39, "view": "+y"}
{"after": 691, "before": 710, "decision": "split", "index": 54, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 693, "before": 710, "decision": "split", "index": 54, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 697, "before": 710, "decision": "split", "index": 54, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 697, "before": 710, "decision": "split", "index": 54, "plane": [0, 0.0890933], "source_area_m2": 0.00041865090545200077, "source_faces": 7, "view": "+y"}
{"after": 698, "before": 710, "decision": "split", "index": 54, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 702, "before": 710, "decision": "split", "index": 54, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 704, "before": 710, "decision": "split", "index": 54, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 703, "before": 710, "decision": "split", "index": 54, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 704, "before": 710, "decision": "split", "index": 54, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 706, "before": 710, "decision": "add", "index": 54, "source_area_m2": 0.00013327085052832583, "source_faces": 4, "view": "+y"}
{"after": 642, "before": 706, "decision": "split", "index": 55, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 687, "before": 706, "decision": "split", "index": 55, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 689, "before": 706, "decision": "split", "index": 55, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 693, "before": 706, "decision": "split", "index": 55, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 693, "before": 706, "decision": "split", "index": 55, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 694, "before": 706, "decision": "split", "index": 55, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 698, "before": 706, "decision": "split", "index": 55, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 700, "before": 706, "decision": "split", "index": 55, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 699, "before": 706, "decision": "split", "index": 55, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 700, "before": 706, "decision": "split", "index": 55, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 702, "before": 706, "decision": "split", "index": 55, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 703, "before": 706, "decision": "add", "index": 55, "source_area_m2": 0.00013018989770637789, "source_faces": 2, "view": "+y"}
{"after": 639, "before": 703, "decision": "split", "index": 56, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 684, "before": 703, "decision": "split", "index": 56, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 686, "before": 703, "decision": "split", "index": 56, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 690, "before": 703, "decision": "split", "index": 56, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 690, "before": 703, "decision": "split", "index": 56, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 691, "before": 703, "decision": "split", "index": 56, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 695, "before": 703, "decision": "split", "index": 56, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 697, "before": 703, "decision": "split", "index": 56, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 696, "before": 703, "decision": "split", "index": 56, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 697, "before": 703, "decision": "split", "index": 56, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 699, "before": 703, "decision": "split", "index": 56, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 700, "before": 703, "decision": "add", "index": 56, "source_area_m2": 0.0001286077549332594, "source_faces": 2, "view": "+y"}
{"after": 636, "before": 700, "decision": "split", "index": 57, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 681, "before": 700, "decision": "split", "index": 57, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 683, "before": 700, "decision": "split", "index": 57, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 687, "before": 700, "decision": "split", "index": 57, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 687, "before": 700, "decision": "split", "index": 57, "plane": [0, 0.0890933], "source_area_m2": 0.00041865090545200077, "source_faces": 7, "view": "+y"}
{"after": 688, "before": 700, "decision": "split", "index": 57, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 692, "before": 700, "decision": "split", "index": 57, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 694, "before": 700, "decision": "split", "index": 57, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 693, "before": 700, "decision": "split", "index": 57, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 694, "before": 700, "decision": "split", "index": 57, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 696, "before": 700, "decision": "split", "index": 57, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 697, "before": 700, "decision": "add", "index": 57, "source_area_m2": 0.00012763281988624253, "source_faces": 2, "view": "+y"}
{"after": 633, "before": 697, "decision": "split", "index": 58, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 678, "before": 697, "decision": "split", "index": 58, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 680, "before": 697, "decision": "split", "index": 58, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 684, "before": 697, "decision": "split", "index": 58, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 684, "before": 697, "decision": "split", "index": 58, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 685, "before": 697, "decision": "split", "index": 58, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 689, "before": 697, "decision": "split", "index": 58, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 691, "before": 697, "decision": "split", "index": 58, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 690, "before": 697, "decision": "split", "index": 58, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 691, "before": 697, "decision": "split", "index": 58, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 693, "before": 697, "decision": "split", "index": 58, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 694, "before": 697, "decision": "add", "index": 58, "source_area_m2": 0.00012663351531943542, "source_faces": 3, "view": "+y"}
{"after": 630, "before": 694, "decision": "split", "index": 59, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 675, "before": 694, "decision": "split", "index": 59, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479703, "source_faces": 10, "view": "+y"}
{"after": 677, "before": 694, "decision": "split", "index": 59, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 681, "before": 694, "decision": "split", "index": 59, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 681, "before": 694, "decision": "split", "index": 59, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 682, "before": 694, "decision": "split", "index": 59, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 686, "before": 694, "decision": "split", "index": 59, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 688, "before": 694, "decision": "split", "index": 59, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 687, "before": 694, "decision": "split", "index": 59, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 688, "before": 694, "decision": "split", "index": 59, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 690, "before": 694, "decision": "split", "index": 59, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 691, "before": 694, "decision": "add", "index": 59, "source_area_m2": 0.00012652076512188607, "source_faces": 2, "view": "+y"}
{"after": 627, "before": 691, "decision": "split", "index": 60, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 672, "before": 691, "decision": "split", "index": 60, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 674, "before": 691, "decision": "split", "index": 60, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 678, "before": 691, "decision": "split", "index": 60, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 678, "before": 691, "decision": "split", "index": 60, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 679, "before": 691, "decision": "split", "index": 60, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 683, "before": 691, "decision": "split", "index": 60, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 685, "before": 691, "decision": "split", "index": 60, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 684, "before": 691, "decision": "split", "index": 60, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 685, "before": 691, "decision": "split", "index": 60, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 687, "before": 691, "decision": "split", "index": 60, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 688, "before": 691, "decision": "add", "index": 60, "source_area_m2": 0.0001263725135854491, "source_faces": 2, "view": "+y"}
{"after": 624, "before": 688, "decision": "split", "index": 61, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 669, "before": 688, "decision": "split", "index": 61, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 671, "before": 688, "decision": "split", "index": 61, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 675, "before": 688, "decision": "split", "index": 61, "plane": [0, -0.144968055], "source_area_m2": 0.0004714626667278641, "source_faces": 7, "view": "+y"}
{"after": 675, "before": 688, "decision": "split", "index": 61, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 676, "before": 688, "decision": "split", "index": 61, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 680, "before": 688, "decision": "split", "index": 61, "plane": [2, 0.30311855499999996], "source_area_m2": 0.0003082742323472218, "source_faces": 7, "view": "+y"}
{"after": 682, "before": 688, "decision": "split", "index": 61, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 681, "before": 688, "decision": "split", "index": 61, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 682, "before": 688, "decision": "split", "index": 61, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 684, "before": 688, "decision": "split", "index": 61, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 685, "before": 688, "decision": "add", "index": 61, "source_area_m2": 0.0001250358905823208, "source_faces": 2, "view": "+y"}
{"after": 621, "before": 685, "decision": "split", "index": 62, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 666, "before": 685, "decision": "split", "index": 62, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 668, "before": 685, "decision": "split", "index": 62, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 672, "before": 685, "decision": "split", "index": 62, "plane": [0, -0.144968055], "source_area_m2": 0.00047146266672786413, "source_faces": 7, "view": "+y"}
{"after": 672, "before": 685, "decision": "split", "index": 62, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 673, "before": 685, "decision": "split", "index": 62, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723944, "source_faces": 6, "view": "+y"}
{"after": 677, "before": 685, "decision": "split", "index": 62, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 679, "before": 685, "decision": "split", "index": 62, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 678, "before": 685, "decision": "split", "index": 62, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 679, "before": 685, "decision": "split", "index": 62, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 681, "before": 685, "decision": "split", "index": 62, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 682, "before": 685, "decision": "add", "index": 62, "source_area_m2": 0.00012413497295454232, "source_faces": 2, "view": "+y"}
{"after": 618, "before": 682, "decision": "split", "index": 63, "plane": [0, -0.01260664999999999], "source_area_m2": 0.0025091102682353516, "source_faces": 39, "view": "+y"}
{"after": 663, "before": 682, "decision": "split", "index": 63, "plane": [0, -0.07959933999999999], "source_area_m2": 0.0006953529251479702, "source_faces": 10, "view": "+y"}
{"after": 665, "before": 682, "decision": "split", "index": 63, "plane": [0, -0.060461], "source_area_m2": 0.000536366267625765, "source_faces": 8, "view": "+y"}
{"after": 669, "before": 682, "decision": "split", "index": 63, "plane": [0, -0.144968055], "source_area_m2": 0.00047146266672786413, "source_faces": 7, "view": "+y"}
{"after": 669, "before": 682, "decision": "split", "index": 63, "plane": [0, 0.0890933], "source_area_m2": 0.0004186509054520007, "source_faces": 7, "view": "+y"}
{"after": 670, "before": 682, "decision": "split", "index": 63, "plane": [0, 0.02558536], "source_area_m2": 0.0003531042781723943, "source_faces": 6, "view": "+y"}
{"after": 674, "before": 682, "decision": "split", "index": 63, "plane": [2, 0.30311855499999996], "source_area_m2": 0.00030827423234722185, "source_faces": 7, "view": "+y"}
{"after": 676, "before": 682, "decision": "split", "index": 63, "plane": [0, 0.09076756], "source_area_m2": 0.00020283994285920116, "source_faces": 3, "view": "+y"}
{"after": 675, "before": 682, "decision": "split", "index": 63, "plane": [0, 0.039110125], "source_area_m2": 0.00020247430867165926, "source_faces": 3, "view": "+y"}
{"after": 676, "before": 682, "decision": "split", "index": 63, "plane": [2, 0.31852743], "source_area_m2": 0.0001727806357695906, "source_faces": 4, "view": "+y"}
{"after": 678, "before": 682, "decision": "split", "index": 63, "plane": [0, -0.15310069], "source_area_m2": 0.00013205589287216006, "source_faces": 2, "view": "+y"}
{"after": 680, "before": 682, "decision": "add", "index": 63, "source_area_m2": 0.00012301615675979535, "source_faces": 2, "view": "+y"}
```


## seat-v1/A6 deficit fills; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/9 patches, 0 hulls; skipped 121 without a hit and 31 with d>80 mm. Before {'missing': 121, 'short_cells': 10351, 'max_short_mm': 156.5651, 'phantom_cells': 0, 'max_phantom_mm': 0.3331}; after {'missing': 121, 'short_cells': 10351, 'max_short_mm': 156.5651, 'phantom_cells': 0, 'max_phantom_mm': 0.3331}.

- #1 at [37, 2]: 10245 cells, 2276.690 cm³ deficit, remaining budget, 0 hulls.
- #2 at [84, 68]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #3 at [106, 106]: 1 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #4 at [109, 105]: 1 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #5 at [130, 110]: 51 cells, 14.101 cm³ deficit, remaining budget, 0 hulls.
- #6 at [137, 8]: 16 cells, 1.768 cm³ deficit, remaining budget, 0 hulls.
- #7 at [141, 116]: 1 cells, 0.287 cm³ deficit, no 3x3, 0 hulls.
- #8 at [142, 114]: 3 cells, 0.792 cm³ deficit, no 3x3, 0 hulls.
- #9 at [144, 113]: 1 cells, 0.570 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: budget, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
