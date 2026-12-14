# ABO B071PDYXKC: amazon brand – rivet ava mid-century modern upholstered ottoman, light grey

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

Bounded convex hulls: 5 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.3994841 of 1.3994841 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -x late 117.91 cm² (7.477%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 531, "before": 744, "decision": "add", "index": 5, "source_area_m2": 0.05612603529469422, "source_faces": 144, "view": "-x"}
{"after": 463, "before": 531, "decision": "add", "index": 6, "source_area_m2": 0.011850935825778324, "source_faces": 29, "view": "-x"}
{"after": 403, "before": 463, "decision": "add", "index": 7, "source_area_m2": 0.005634124981958316, "source_faces": 23, "view": "-x"}
{"after": 382, "before": 403, "decision": "add", "index": 8, "source_area_m2": 0.005519310936548777, "source_faces": 7, "view": "-x"}
{"after": 361, "before": 382, "decision": "add", "index": 9, "source_area_m2": 0.005519310936548777, "source_faces": 7, "view": "-x"}
{"after": 339, "before": 361, "decision": "add", "index": 10, "source_area_m2": 0.004501695128472012, "source_faces": 10, "view": "-x"}
{"after": 330, "before": 339, "decision": "add", "index": 11, "source_area_m2": 0.004181054392907976, "source_faces": 7, "view": "-x"}
{"after": 317, "before": 330, "decision": "add", "index": 12, "source_area_m2": 0.004099711137610253, "source_faces": 7, "view": "-x"}
{"after": 304, "before": 317, "decision": "add", "index": 13, "source_area_m2": 0.004099711137610252, "source_faces": 7, "view": "-x"}
{"after": 286, "before": 304, "decision": "add", "index": 14, "source_area_m2": 0.003812450256698048, "source_faces": 7, "view": "-x"}
{"after": 240, "before": 286, "decision": "add", "index": 15, "source_area_m2": 0.003748964278530563, "source_faces": 19, "view": "-x"}
{"after": 233, "before": 240, "decision": "add", "index": 16, "source_area_m2": 0.0036745435826936565, "source_faces": 6, "view": "-x"}
{"after": 219, "before": 233, "decision": "add", "index": 17, "source_area_m2": 0.003580770132509944, "source_faces": 6, "view": "-x"}
{"after": 206, "before": 219, "decision": "add", "index": 18, "source_area_m2": 0.003470016531778433, "source_faces": 6, "view": "-x"}
{"after": 193, "before": 206, "decision": "add", "index": 19, "source_area_m2": 0.003470016531778433, "source_faces": 6, "view": "-x"}
{"after": 178, "before": 193, "decision": "add", "index": 20, "source_area_m2": 0.0032981052163388327, "source_faces": 11, "view": "-x"}
{"after": 164, "before": 178, "decision": "add", "index": 21, "source_area_m2": 0.002896974471364238, "source_faces": 6, "view": "-x"}
{"after": 157, "before": 164, "decision": "add", "index": 22, "source_area_m2": 0.0028715117825156384, "source_faces": 3, "view": "-x"}
{"after": 150, "before": 157, "decision": "add", "index": 23, "source_area_m2": 0.0028715117825156384, "source_faces": 3, "view": "-x"}
{"after": 140, "before": 150, "decision": "add", "index": 24, "source_area_m2": 0.001901359781625214, "source_faces": 4, "view": "-x"}
{"after": 130, "before": 140, "decision": "add", "index": 25, "source_area_m2": 0.0019013597816252138, "source_faces": 4, "view": "-x"}
{"after": 124, "before": 130, "decision": "add", "index": 26, "source_area_m2": 0.0017933470644163154, "source_faces": 5, "view": "-x"}
{"after": 118, "before": 124, "decision": "add", "index": 27, "source_area_m2": 0.0017331207783089532, "source_faces": 4, "view": "-x"}
{"after": 112, "before": 118, "decision": "add", "index": 28, "source_area_m2": 0.001580494761825954, "source_faces": 6, "view": "-x"}
{"after": 107, "before": 112, "decision": "add", "index": 29, "source_area_m2": 0.0013637242412958728, "source_faces": 2, "view": "-x"}
{"after": 98, "before": 107, "decision": "add", "index": 30, "source_area_m2": 0.000987927960595216, "source_faces": 2, "view": "-x"}
{"after": 89, "before": 98, "decision": "add", "index": 31, "source_area_m2": 0.0009879279605952158, "source_faces": 2, "view": "-x"}
{"after": 87, "before": 89, "decision": "add", "index": 32, "source_area_m2": 0.0009143305767169694, "source_faces": 2, "view": "-x"}
{"after": 85, "before": 87, "decision": "add", "index": 33, "source_area_m2": 0.0009143305767169693, "source_faces": 2, "view": "-x"}
{"after": 80, "before": 85, "decision": "add", "index": 34, "source_area_m2": 0.0008406365873390959, "source_faces": 3, "view": "-x"}
{"after": 74, "before": 80, "decision": "add", "index": 35, "source_area_m2": 0.0008105047713486745, "source_faces": 4, "view": "-x"}
{"after": 73, "before": 74, "decision": "split", "index": 36, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 73, "before": 74, "decision": "split", "index": 36, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 68, "before": 74, "decision": "split", "index": 36, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 68, "before": 74, "decision": "split", "index": 36, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 72, "before": 74, "decision": "add", "index": 36, "source_area_m2": 0.0006864837546489426, "source_faces": 2, "view": "-x"}
{"after": 71, "before": 72, "decision": "split", "index": 37, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 71, "before": 72, "decision": "split", "index": 37, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 66, "before": 72, "decision": "split", "index": 37, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 66, "before": 72, "decision": "split", "index": 37, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 69, "before": 72, "decision": "add", "index": 37, "source_area_m2": 0.0006671666301338536, "source_faces": 2, "view": "-x"}
{"after": 68, "before": 69, "decision": "split", "index": 38, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 68, "before": 69, "decision": "split", "index": 38, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 63, "before": 69, "decision": "split", "index": 38, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 63, "before": 69, "decision": "split", "index": 38, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 67, "before": 69, "decision": "add", "index": 38, "source_area_m2": 0.0006442822525960083, "source_faces": 2, "view": "-x"}
{"after": 66, "before": 67, "decision": "split", "index": 39, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 66, "before": 67, "decision": "split", "index": 39, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 61, "before": 67, "decision": "split", "index": 39, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 61, "before": 67, "decision": "split", "index": 39, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 65, "before": 67, "decision": "add", "index": 39, "source_area_m2": 0.0006442822525960083, "source_faces": 2, "view": "-x"}
{"after": 64, "before": 65, "decision": "split", "index": 40, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 64, "before": 65, "decision": "split", "index": 40, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 59, "before": 65, "decision": "split", "index": 40, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 59, "before": 65, "decision": "split", "index": 40, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 63, "before": 65, "decision": "add", "index": 40, "source_area_m2": 0.0006264970389621409, "source_faces": 1, "view": "-x"}
{"after": 62, "before": 63, "decision": "split", "index": 41, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 62, "before": 63, "decision": "split", "index": 41, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 57, "before": 63, "decision": "split", "index": 41, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 57, "before": 63, "decision": "split", "index": 41, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 61, "before": 63, "decision": "add", "index": 41, "source_area_m2": 0.0006208066455966052, "source_faces": 1, "view": "-x"}
{"after": 60, "before": 61, "decision": "split", "index": 42, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 60, "before": 61, "decision": "split", "index": 42, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 55, "before": 61, "decision": "split", "index": 42, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 55, "before": 61, "decision": "split", "index": 42, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 60, "before": 61, "decision": "add", "index": 42, "source_area_m2": 0.0005854124786010422, "source_faces": 1, "view": "-x"}
{"after": 59, "before": 60, "decision": "split", "index": 43, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 59, "before": 60, "decision": "split", "index": 43, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 54, "before": 60, "decision": "split", "index": 43, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 54, "before": 60, "decision": "split", "index": 43, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 59, "before": 60, "decision": "add", "index": 43, "source_area_m2": 0.000585412478601042, "source_faces": 1, "view": "-x"}
{"after": 58, "before": 59, "decision": "split", "index": 44, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 58, "before": 59, "decision": "split", "index": 44, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 53, "before": 59, "decision": "split", "index": 44, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 53, "before": 59, "decision": "split", "index": 44, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 57, "before": 59, "decision": "add", "index": 44, "source_area_m2": 0.0004766114013489772, "source_faces": 2, "view": "-x"}
{"after": 56, "before": 57, "decision": "split", "index": 45, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 56, "before": 57, "decision": "split", "index": 45, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 51, "before": 57, "decision": "split", "index": 45, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 51, "before": 57, "decision": "split", "index": 45, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 56, "before": 57, "decision": "add", "index": 45, "source_area_m2": 0.0004029736408522306, "source_faces": 1, "view": "-x"}
{"after": 55, "before": 56, "decision": "split", "index": 46, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 55, "before": 56, "decision": "split", "index": 46, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 50, "before": 56, "decision": "split", "index": 46, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 50, "before": 56, "decision": "split", "index": 46, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 55, "before": 56, "decision": "add", "index": 46, "source_area_m2": 0.0003472646592540567, "source_faces": 1, "view": "-x"}
{"after": 54, "before": 55, "decision": "split", "index": 47, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 54, "before": 55, "decision": "split", "index": 47, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 49, "before": 55, "decision": "split", "index": 47, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 49, "before": 55, "decision": "split", "index": 47, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 54, "before": 55, "decision": "add", "index": 47, "source_area_m2": 0.00033301686050305845, "source_faces": 1, "view": "-x"}
{"after": 53, "before": 54, "decision": "split", "index": 48, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 53, "before": 54, "decision": "split", "index": 48, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 48, "before": 54, "decision": "split", "index": 48, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 48, "before": 54, "decision": "split", "index": 48, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 53, "before": 54, "decision": "add", "index": 48, "source_area_m2": 0.0003297769736278446, "source_faces": 1, "view": "-x"}
{"after": 52, "before": 53, "decision": "split", "index": 49, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 52, "before": 53, "decision": "split", "index": 49, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 47, "before": 53, "decision": "split", "index": 49, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 47, "before": 53, "decision": "split", "index": 49, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 52, "before": 53, "decision": "add", "index": 49, "source_area_m2": 0.0003157218518511769, "source_faces": 1, "view": "-x"}
{"after": 51, "before": 52, "decision": "split", "index": 50, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 51, "before": 52, "decision": "split", "index": 50, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 46, "before": 52, "decision": "split", "index": 50, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 46, "before": 52, "decision": "split", "index": 50, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 51, "before": 52, "decision": "add", "index": 50, "source_area_m2": 0.00028960884748993734, "source_faces": 1, "view": "-x"}
{"after": 50, "before": 51, "decision": "split", "index": 51, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 50, "before": 51, "decision": "split", "index": 51, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 45, "before": 51, "decision": "split", "index": 51, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 45, "before": 51, "decision": "split", "index": 51, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 50, "before": 51, "decision": "add", "index": 51, "source_area_m2": 0.0002701159967379741, "source_faces": 1, "view": "-x"}
{"after": 49, "before": 50, "decision": "split", "index": 52, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 49, "before": 50, "decision": "split", "index": 52, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 44, "before": 50, "decision": "split", "index": 52, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 44, "before": 50, "decision": "split", "index": 52, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 49, "before": 50, "decision": "add", "index": 52, "source_area_m2": 0.0002645828579368888, "source_faces": 1, "view": "-x"}
{"after": 48, "before": 49, "decision": "split", "index": 53, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 48, "before": 49, "decision": "split", "index": 53, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 43, "before": 49, "decision": "split", "index": 53, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 43, "before": 49, "decision": "split", "index": 53, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 48, "before": 49, "decision": "add", "index": 53, "source_area_m2": 0.0002628372842165112, "source_faces": 1, "view": "-x"}
{"after": 47, "before": 48, "decision": "split", "index": 54, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 47, "before": 48, "decision": "split", "index": 54, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 42, "before": 48, "decision": "split", "index": 54, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 42, "before": 48, "decision": "split", "index": 54, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 40, "before": 48, "decision": "add", "index": 54, "source_area_m2": 0.00019353913108350305, "source_faces": 4, "view": "-x"}
{"after": 39, "before": 40, "decision": "split", "index": 55, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 39, "before": 40, "decision": "split", "index": 55, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 34, "before": 40, "decision": "split", "index": 55, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 34, "before": 40, "decision": "split", "index": 55, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 39, "before": 40, "decision": "add", "index": 55, "source_area_m2": 0.00017567391719796035, "source_faces": 1, "view": "-x"}
{"after": 38, "before": 39, "decision": "split", "index": 56, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 38, "before": 39, "decision": "split", "index": 56, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 33, "before": 39, "decision": "split", "index": 56, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 33, "before": 39, "decision": "split", "index": 56, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 38, "before": 39, "decision": "add", "index": 56, "source_area_m2": 0.00015967449219650884, "source_faces": 1, "view": "-x"}
{"after": 37, "before": 38, "decision": "split", "index": 57, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 37, "before": 38, "decision": "split", "index": 57, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 32, "before": 38, "decision": "split", "index": 57, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 32, "before": 38, "decision": "split", "index": 57, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 34, "before": 38, "decision": "add", "index": 57, "source_area_m2": 0.00013914236728063508, "source_faces": 1, "view": "-x"}
{"after": 33, "before": 34, "decision": "split", "index": 58, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 33, "before": 34, "decision": "split", "index": 58, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 28, "before": 34, "decision": "split", "index": 58, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 28, "before": 34, "decision": "split", "index": 58, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 29, "before": 34, "decision": "add", "index": 58, "source_area_m2": 8.874790249775603e-05, "source_faces": 5, "view": "-x"}
{"after": 28, "before": 29, "decision": "split", "index": 59, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 28, "before": 29, "decision": "split", "index": 59, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 23, "before": 29, "decision": "split", "index": 59, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 23, "before": 29, "decision": "split", "index": 59, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 27, "before": 29, "decision": "add", "index": 59, "source_area_m2": 6.552744252932774e-05, "source_faces": 1, "view": "-x"}
{"after": 26, "before": 27, "decision": "split", "index": 60, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 26, "before": 27, "decision": "split", "index": 60, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 21, "before": 27, "decision": "split", "index": 60, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 21, "before": 27, "decision": "split", "index": 60, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 18, "before": 27, "decision": "add", "index": 60, "source_area_m2": 4.262760281863494e-05, "source_faces": 4, "view": "-x"}
{"after": 17, "before": 18, "decision": "split", "index": 61, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 17, "before": 18, "decision": "split", "index": 61, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 12, "before": 18, "decision": "split", "index": 61, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 12, "before": 18, "decision": "split", "index": 61, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 17, "before": 18, "decision": "add", "index": 61, "source_area_m2": 4.120896797856367e-05, "source_faces": 1, "view": "-x"}
{"after": 16, "before": 17, "decision": "split", "index": 62, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 16, "before": 17, "decision": "split", "index": 62, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 11, "before": 17, "decision": "split", "index": 62, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 11, "before": 17, "decision": "split", "index": 62, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 15, "before": 17, "decision": "add", "index": 62, "source_area_m2": 2.936582555445265e-05, "source_faces": 1, "view": "-x"}
{"after": 14, "before": 15, "decision": "split", "index": 63, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 14, "before": 15, "decision": "split", "index": 63, "plane": [0, -0.030423925], "source_area_m2": 0.0007706240655804586, "source_faces": 1, "view": "-x"}
{"after": 9, "before": 15, "decision": "split", "index": 63, "plane": [0, -0.21951244], "source_area_m2": 0.000688378662471626, "source_faces": 1, "view": "-x"}
{"after": 9, "before": 15, "decision": "split", "index": 63, "plane": [0, -0.21951244], "source_area_m2": 0.0006883786624716259, "source_faces": 1, "view": "-x"}
{"after": 14, "before": 15, "decision": "add", "index": 63, "source_area_m2": 5.667933296522533e-06, "source_faces": 1, "view": "-x"}
```

Separate variant of `objects/abo/b07p8sthbd`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/5 patches, 0 hulls; skipped 0 without a hit and 20 with d>80 mm. Before {'missing': 0, 'short_cells': 7607, 'max_short_mm': 147.6423, 'phantom_cells': 0, 'max_phantom_mm': 0.554}; after {'missing': 0, 'short_cells': 7607, 'max_short_mm': 147.6423, 'phantom_cells': 0, 'max_phantom_mm': 0.554}.

- #1 at [33, 3]: 8 cells, 1.267 cm³ deficit, no 3x3, 0 hulls.
- #2 at [33, 117]: 12 cells, 1.802 cm³ deficit, no 3x3, 0 hulls.
- #3 at [33, 121]: 12 cells, 1.360 cm³ deficit, no 3x3, 0 hulls.
- #4 at [34, 3]: 7551 cells, 1363.324 cm³ deficit, remaining budget, 0 hulls.
- #5 at [35, 87]: 4 cells, 0.466 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
