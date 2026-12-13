# ABO B07B4XK5V7: amazon brand – stone & beam corsa contemporary metal bed with headboard, queen, dark bronze

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 147 → 17. Baseline covered scan area 13.8994477 of 14.0095334 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,210,span,5,5,0,-0.5133332519999999,147,120,keep
fine1,221,span,6,49,0,0.17111108399999994,120,96,keep
coarse1,12,span,1,1,2,0.1853004062,96,92,keep
coarse1,0,span,0,0,2,0.1853004062,92,88,keep
coarse1,38,span,3,53,0,0.7186665527999999,88,75,keep
coarse1,26,span,1,55,0,-0.7186665527999999,75,62,keep
fine1,112,0,12,6,0,-0.5133332519999999,62,53,keep
coarse0,33,span,16,9,1,0.15258191339999994,53,49,keep
fine1,251,span,55,47,0,0.5133332519999999,49,37,keep
fine1,245,span,52,44,0,-0.5133332519999999,37,25,keep
fine1,123,0,13,61,0,0.17111108399999994,25,17,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: +z late 710.23 cm² (2.049%).

For late hits, fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 1621, "before": 3912, "decision": "add", "index": 59, "source_area_m2": 0.2588614434936317, "source_faces": 419, "view": "+z"}
```
