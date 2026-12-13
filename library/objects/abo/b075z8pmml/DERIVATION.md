# ABO B075Z8PMML: amazon brand – stone & beam bateman casual rustic wood platform bed frame with tall headboard, queen, brown

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 28 → 30 (budget 64). Lost through-rays and signed premature hits: 14 → 14. Baseline covered scan area 25.3917179 of 25.3944465 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: +z late 497.14 cm² (1.334%).

For late hits, fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 925, "before": 2627, "decision": "split", "index": 28, "plane": [1, -0.18221568999999999], "source_area_m2": 0.4155353748267668, "source_faces": 305, "view": "+z"}
{"after": 2602, "before": 2627, "decision": "add", "index": 28, "source_area_m2": 0.005957304290554931, "source_faces": 2, "view": "+z"}
{"after": 900, "before": 2602, "decision": "split", "index": 29, "plane": [1, -0.18221568999999999], "source_area_m2": 0.4155353748267667, "source_faces": 305, "view": "+z"}
{"after": 1043, "before": 2602, "decision": "split", "index": 29, "plane": [0, 0.196491615], "source_area_m2": 0.2751697475407724, "source_faces": 263, "view": "+z"}
{"after": 2122, "before": 2602, "decision": "split", "index": 29, "plane": [1, 0.276833445], "source_area_m2": 0.14036562728599436, "source_faces": 58, "view": "+z"}
{"after": 2146, "before": 2602, "decision": "split", "index": 29, "plane": [0, -0.09728992749999998], "source_area_m2": 0.06647472168171144, "source_faces": 59, "view": "+z"}
{"after": 1365, "before": 2602, "decision": "split", "index": 29, "plane": [1, -0.6394346649999999], "source_area_m2": 0.20869502585906097, "source_faces": 216, "view": "+z"}
{"after": 2290, "before": 2602, "decision": "split", "index": 29, "plane": [1, 0.04730887750000002], "source_area_m2": 0.0826682308667792, "source_faces": 47, "view": "+z"}
{"after": 2434, "before": 2602, "decision": "split", "index": 29, "plane": [1, 0.5063580125000001], "source_area_m2": 0.05769739641921518, "source_faces": 23, "view": "+z"}
{"after": 2433, "before": 2602, "decision": "split", "index": 29, "plane": [0, -0.24418069874999998], "source_area_m2": 0.03068928900750318, "source_faces": 30, "view": "+z"}
{"after": 2315, "before": 2602, "decision": "split", "index": 29, "plane": [0, 0.04960084375000001], "source_area_m2": 0.03578543267420825, "source_faces": 37, "view": "+z"}
{"after": 1495, "before": 2602, "decision": "split", "index": 29, "plane": [0, 0.4901160375], "source_area_m2": 0.13903201065568385, "source_faces": 173, "view": "+z"}
{"after": 2246, "before": 2602, "decision": "split", "index": 29, "plane": [1, -0.41082517749999997], "source_area_m2": 0.0696630152033771, "source_faces": 55, "view": "+z"}
{"after": 2410, "before": 2602, "decision": "add", "index": 29, "source_area_m2": 0.046781832028611, "source_faces": 32, "view": "+z"}
```
