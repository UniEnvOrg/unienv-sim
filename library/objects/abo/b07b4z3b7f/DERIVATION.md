# ABO B07B4Z3B7F: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 7 → 7. Baseline covered scan area 28.0841129 of 28.0841129 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 683.54 cm² (1.736%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1845, "before": 3634, "decision": "split", "index": 48, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292692, "source_faces": 227, "view": "+z"}
{"after": 2092, "before": 3634, "decision": "split", "index": 48, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 3544, "before": 3634, "decision": "add", "index": 48, "source_area_m2": 0.016533715553787524, "source_faces": 25, "view": "+z"}
{"after": 1755, "before": 3544, "decision": "split", "index": 49, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292692, "source_faces": 227, "view": "+z"}
{"after": 2002, "before": 3544, "decision": "split", "index": 49, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904148, "source_faces": 220, "view": "+z"}
{"after": 3538, "before": 3544, "decision": "add", "index": 49, "source_area_m2": 0.007219061552175799, "source_faces": 2, "view": "+z"}
{"after": 1749, "before": 3538, "decision": "split", "index": 50, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292692, "source_faces": 227, "view": "+z"}
{"after": 1996, "before": 3538, "decision": "split", "index": 50, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 3531, "before": 3538, "decision": "add", "index": 50, "source_area_m2": 0.007119175915517825, "source_faces": 2, "view": "+z"}
{"after": 1742, "before": 3531, "decision": "split", "index": 51, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292695, "source_faces": 227, "view": "+z"}
{"after": 1989, "before": 3531, "decision": "split", "index": 51, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 3526, "before": 3531, "decision": "add", "index": 51, "source_area_m2": 0.0041846621284547, "source_faces": 2, "view": "+z"}
{"after": 1737, "before": 3526, "decision": "split", "index": 52, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292692, "source_faces": 227, "view": "+z"}
{"after": 1984, "before": 3526, "decision": "split", "index": 52, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 3525, "before": 3526, "decision": "add", "index": 52, "source_area_m2": 0.0002831295029081916, "source_faces": 1, "view": "+z"}
{"after": 1737, "before": 3525, "decision": "split", "index": 53, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292692, "source_faces": 227, "view": "+z"}
{"after": 1983, "before": 3525, "decision": "split", "index": 53, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904148, "source_faces": 220, "view": "+z"}
{"after": 3524, "before": 3525, "decision": "add", "index": 53, "source_area_m2": 3.423273279165039e-05, "source_faces": 1, "view": "+z"}
{"after": 1736, "before": 3524, "decision": "split", "index": 54, "plane": [0, 0.014467894999999894], "source_area_m2": 0.20775082712292692, "source_faces": 227, "view": "+z"}
{"after": 1983, "before": 3524, "decision": "split", "index": 54, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 2669, "before": 3524, "decision": "add", "index": 54, "source_area_m2": 0.10104018693705925, "source_faces": 105, "view": "+z"}
{"after": 1128, "before": 2669, "decision": "split", "index": 55, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904148, "source_faces": 220, "view": "+z"}
{"after": 1725, "before": 2669, "decision": "add", "index": 55, "source_area_m2": 0.11085934420777543, "source_faces": 128, "view": "+z"}
{"after": 184, "before": 1725, "decision": "split", "index": 56, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 1716, "before": 1725, "decision": "add", "index": 56, "source_area_m2": 0.0034488908629546123, "source_faces": 6, "view": "+z"}
{"after": 175, "before": 1716, "decision": "split", "index": 57, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 1714, "before": 1716, "decision": "add", "index": 57, "source_area_m2": 0.0004750399067635165, "source_faces": 2, "view": "+z"}
{"after": 173, "before": 1714, "decision": "split", "index": 58, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 1712, "before": 1714, "decision": "add", "index": 58, "source_area_m2": 0.0003090164693434317, "source_faces": 2, "view": "+z"}
{"after": 171, "before": 1712, "decision": "split", "index": 59, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 1711, "before": 1712, "decision": "add", "index": 59, "source_area_m2": 9.752672871598943e-05, "source_faces": 1, "view": "+z"}
{"after": 170, "before": 1711, "decision": "split", "index": 60, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904148, "source_faces": 220, "view": "+z"}
{"after": 1706, "before": 1711, "decision": "add", "index": 60, "source_area_m2": 8.778250283085952e-05, "source_faces": 2, "view": "+z"}
{"after": 165, "before": 1706, "decision": "split", "index": 61, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 1704, "before": 1706, "decision": "add", "index": 61, "source_area_m2": 7.840700738503864e-05, "source_faces": 2, "view": "+z"}
{"after": 163, "before": 1704, "decision": "split", "index": 62, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904145, "source_faces": 220, "view": "+z"}
{"after": 1703, "before": 1704, "decision": "add", "index": 62, "source_area_m2": 2.2342614173304364e-05, "source_faces": 1, "view": "+z"}
{"after": 162, "before": 1703, "decision": "split", "index": 63, "plane": [1, 0.01646715500000012], "source_area_m2": 0.18804513018904148, "source_faces": 220, "view": "+z"}
{"after": 1702, "before": 1703, "decision": "add", "index": 63, "source_area_m2": 1.6644932282722438e-05, "source_faces": 1, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 7 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
