# ABO B073P3562J: rivet lux bendable arm marble and brass table desk lamp with light bulb, glass shade

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 1 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 43 → 51 (budget 64). Lost through-rays and signed premature hits: 27 → 6. Baseline covered scan area 0.2494295 of 0.2494785 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,163,0,2,2,0,-0.018570272,27,28,no_gain
fine1,164,0,2,2,0,0.0,27,28,no_gain
fine1,165,0,2,2,0,0.018570271999999995,27,28,no_gain
fine1,168,0,2,2,0,-0.055710815999999996,27,27,no_gain
fine1,169,0,2,2,0,-0.037140544,27,27,no_gain
fine1,173,0,2,2,0,0.03714054399999999,27,25,keep
fine1,163,0,2,43,2,0.313384758,25,22,keep
fine1,168,0,3,46,2,0.32644245625,22,20,keep
depth-z,1212,early,4,48,1,-0.09702395675000001,1602,1231,keep
depth-x,8214,early,8,4,2,0.40867605209923663,799,575,keep
depth-z,589,early,4,49,0,-0.024373482000000002,543,350,keep
depth-z,1621,early,3,47,0,-0.042943753999999994,350,324,keep
depth-z,1222,early,7,50,0,-0.04062247,324,127,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: -z early 100.02 cm² (22.992%), -y early 22.77 cm² (7.832%), -x early 19.58 cm² (6.710%), +x early 19.58 cm² (6.710%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

0.2.0: Open the underside of the desk lamp shade around the bulb and refine the articulated-looking static arm.
