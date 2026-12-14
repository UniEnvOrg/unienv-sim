# ABO B07MJL48NG: ravenna home 2-drawer kitchen cart, denim wood

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 43 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 8.6731995 of 9.0773064 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -y late 871.68 cm² (21.071%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 4913, "before": 5489, "decision": "add", "index": 43, "source_area_m2": 0.011035306592389348, "source_faces": 4, "view": "-y"}
{"after": 4337, "before": 4913, "decision": "add", "index": 44, "source_area_m2": 0.011035301995191833, "source_faces": 4, "view": "-y"}
{"after": 3770, "before": 4337, "decision": "add", "index": 45, "source_area_m2": 0.01091429291953067, "source_faces": 4, "view": "-y"}
{"after": 3203, "before": 3770, "decision": "add", "index": 46, "source_area_m2": 0.010914288372746227, "source_faces": 4, "view": "-y"}
{"after": 2691, "before": 3203, "decision": "add", "index": 47, "source_area_m2": 0.01083056365907398, "source_faces": 2, "view": "-y"}
{"after": 2115, "before": 2691, "decision": "add", "index": 48, "source_area_m2": 0.010830547879867007, "source_faces": 2, "view": "-y"}
{"after": 1611, "before": 2115, "decision": "add", "index": 49, "source_area_m2": 0.01071179520651298, "source_faces": 2, "view": "-y"}
{"after": 1044, "before": 1611, "decision": "add", "index": 50, "source_area_m2": 0.010711779600341505, "source_faces": 2, "view": "-y"}
{"after": 611, "before": 1044, "decision": "split", "index": 51, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 605, "before": 1044, "decision": "split", "index": 51, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1043, "before": 1044, "decision": "add", "index": 51, "source_area_m2": 0.00011977573269654624, "source_faces": 1, "view": "-y"}
{"after": 610, "before": 1043, "decision": "split", "index": 52, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 604, "before": 1043, "decision": "split", "index": 52, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1037, "before": 1043, "decision": "add", "index": 52, "source_area_m2": 6.080062263302188e-05, "source_faces": 6, "view": "-y"}
{"after": 604, "before": 1037, "decision": "split", "index": 53, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 598, "before": 1037, "decision": "split", "index": 53, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1033, "before": 1037, "decision": "add", "index": 53, "source_area_m2": 4.053355299477836e-05, "source_faces": 4, "view": "-y"}
{"after": 600, "before": 1033, "decision": "split", "index": 54, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 594, "before": 1033, "decision": "split", "index": 54, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1027, "before": 1033, "decision": "split", "index": 54, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1030, "before": 1033, "decision": "add", "index": 54, "source_area_m2": 3.019397362808935e-05, "source_faces": 3, "view": "-y"}
{"after": 597, "before": 1030, "decision": "split", "index": 55, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 591, "before": 1030, "decision": "split", "index": 55, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1024, "before": 1030, "decision": "split", "index": 55, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1023, "before": 1030, "decision": "add", "index": 55, "source_area_m2": 2.5224014824306616e-05, "source_faces": 1, "view": "-y"}
{"after": 590, "before": 1023, "decision": "split", "index": 56, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 584, "before": 1023, "decision": "split", "index": 56, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1017, "before": 1023, "decision": "split", "index": 56, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1016, "before": 1023, "decision": "add", "index": 56, "source_area_m2": 2.5223991570296007e-05, "source_faces": 1, "view": "-y"}
{"after": 583, "before": 1016, "decision": "split", "index": 57, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 577, "before": 1016, "decision": "split", "index": 57, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1010, "before": 1016, "decision": "split", "index": 57, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1014, "before": 1016, "decision": "add", "index": 57, "source_area_m2": 2.02671087753749e-05, "source_faces": 2, "view": "-y"}
{"after": 581, "before": 1014, "decision": "split", "index": 58, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 575, "before": 1014, "decision": "split", "index": 58, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1008, "before": 1014, "decision": "split", "index": 58, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1010, "before": 1014, "decision": "add", "index": 58, "source_area_m2": 1.770892148973686e-05, "source_faces": 2, "view": "-y"}
{"after": 577, "before": 1010, "decision": "split", "index": 59, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 571, "before": 1010, "decision": "split", "index": 59, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1004, "before": 1010, "decision": "split", "index": 59, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1006, "before": 1010, "decision": "add", "index": 59, "source_area_m2": 1.4537309232465474e-05, "source_faces": 3, "view": "-y"}
{"after": 573, "before": 1006, "decision": "split", "index": 60, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 567, "before": 1006, "decision": "split", "index": 60, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 1000, "before": 1006, "decision": "split", "index": 60, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 1002, "before": 1006, "decision": "add", "index": 60, "source_area_m2": 1.4402410882052424e-05, "source_faces": 3, "view": "-y"}
{"after": 569, "before": 1002, "decision": "split", "index": 61, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 563, "before": 1002, "decision": "split", "index": 61, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 996, "before": 1002, "decision": "split", "index": 61, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 998, "before": 1002, "decision": "add", "index": 61, "source_area_m2": 1.440241088205238e-05, "source_faces": 3, "view": "-y"}
{"after": 565, "before": 998, "decision": "split", "index": 62, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 559, "before": 998, "decision": "split", "index": 62, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 992, "before": 998, "decision": "split", "index": 62, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 995, "before": 998, "decision": "add", "index": 62, "source_area_m2": 1.3880567787835902e-05, "source_faces": 2, "view": "-y"}
{"after": 562, "before": 995, "decision": "split", "index": 63, "plane": [0, 0.17026477], "source_area_m2": 0.009209666225664218, "source_faces": 19, "view": "-y"}
{"after": 556, "before": 995, "decision": "split", "index": 63, "plane": [0, -0.163576155], "source_area_m2": 0.009048617145649257, "source_faces": 17, "view": "-y"}
{"after": 989, "before": 995, "decision": "split", "index": 63, "plane": [2, 0.11205541499999999], "source_area_m2": 3.238582500813603e-05, "source_faces": 3, "view": "-y"}
{"after": 992, "before": 995, "decision": "add", "index": 63, "source_area_m2": 1.3880567787835883e-05, "source_faces": 2, "view": "-y"}
```

Separate variant of `objects/abo/b07m7nsyd8`. Built from own scan with independently fitted collider.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
