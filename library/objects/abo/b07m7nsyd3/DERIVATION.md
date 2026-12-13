# ABO B07M7NSYD3: amazon brand – ravenna home 2-drawer kitchen cart, white wood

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

Bounded convex hulls: 43 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 6.5915668 of 7.7238104 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Original proxy regions exceeding the depth limits: -y late 546.73 cm² (13.746%), -y late 543.86 cm² (13.674%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Here 21 added patches (64 total hulls) restore the slats of both cart bins, with small residuals around the handles and rims. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 2840, "before": 3432, "decision": "add", "index": 43, "source_area_m2": 0.010428922541356186, "source_faces": 2, "view": "-y"}
{"after": 2174, "before": 2840, "decision": "add", "index": 44, "source_area_m2": 0.010428916424122806, "source_faces": 2, "view": "-y"}
{"after": 1490, "before": 2174, "decision": "add", "index": 45, "source_area_m2": 0.01042891336550609, "source_faces": 2, "view": "-y"}
{"after": 882, "before": 1490, "decision": "add", "index": 46, "source_area_m2": 0.010428898072422583, "source_faces": 2, "view": "-y"}
{"after": 426, "before": 882, "decision": "add", "index": 47, "source_area_m2": 0.006343312104567686, "source_faces": 6, "view": "-y"}
{"after": 372, "before": 426, "decision": "add", "index": 48, "source_area_m2": 0.0027298546096708016, "source_faces": 2, "view": "-y"}
{"after": 318, "before": 372, "decision": "add", "index": 49, "source_area_m2": 0.002729852271417501, "source_faces": 2, "view": "-y"}
{"after": 264, "before": 318, "decision": "add", "index": 50, "source_area_m2": 0.0027298522714175, "source_faces": 2, "view": "-y"}
{"after": 210, "before": 264, "decision": "add", "index": 51, "source_area_m2": 0.0027298475949108923, "source_faces": 2, "view": "-y"}
{"after": 150, "before": 210, "decision": "add", "index": 52, "source_area_m2": 0.0011143276029468674, "source_faces": 5, "view": "-y"}
{"after": 93, "before": 150, "decision": "add", "index": 53, "source_area_m2": 0.0010768278258715262, "source_faces": 5, "view": "-y"}
{"after": 78, "before": 93, "decision": "add", "index": 54, "source_area_m2": 0.0002648378627546998, "source_faces": 2, "view": "-y"}
{"after": 15, "before": 78, "decision": "add", "index": 55, "source_area_m2": 0.00019571860791999472, "source_faces": 2, "view": "-y"}
{"after": 1, "before": 15, "decision": "add", "index": 56, "source_area_m2": 0.0001308838207078522, "source_faces": 1, "view": "-y"}
{"after": 2822, "before": 3414, "decision": "add", "index": 57, "source_area_m2": 0.010428923905230585, "source_faces": 2, "view": "-y"}
{"after": 2156, "before": 2822, "decision": "add", "index": 58, "source_area_m2": 0.010428917787996405, "source_faces": 2, "view": "-y"}
{"after": 1490, "before": 2156, "decision": "add", "index": 59, "source_area_m2": 0.01042891472937929, "source_faces": 2, "view": "-y"}
{"after": 882, "before": 1490, "decision": "add", "index": 60, "source_area_m2": 0.01042889943629378, "source_faces": 2, "view": "-y"}
{"after": 426, "before": 882, "decision": "add", "index": 61, "source_area_m2": 0.006343311896108438, "source_faces": 6, "view": "-y"}
{"after": 372, "before": 426, "decision": "add", "index": 62, "source_area_m2": 0.0027298546096708, "source_faces": 2, "view": "-y"}
{"after": 318, "before": 372, "decision": "add", "index": 63, "source_area_m2": 0.002729852271417499, "source_faces": 2, "view": "-y"}
```
