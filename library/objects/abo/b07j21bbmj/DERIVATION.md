# ABO B07J21BBMJ: amazonbasics chefsessel, groß und hoch black executive chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

63 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 15 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 480.899 mm, settled 491.590 mm.

## Guided split log

Bounded convex hulls: 48 → 63 (budget 64). Lost through-rays and signed premature hits: 103 → 37. Baseline covered scan area 4.6372332 of 4.6785167 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,32,span,0,0,0,0.0,103,100,keep
coarse1,32,span,48,47,0,0.0,100,100,no_gain
coarse1,33,span,48,47,0,0.054909659699999946,100,100,no_gain
fine1,128,span,48,47,0,-0.07844237099999998,100,100,no_gain
fine1,130,span,48,47,0,0.07844237099999996,100,100,no_gain
fine1,131,span,48,47,0,0.1568847419999999,100,100,no_gain
fine1,134,0,48,47,0,-0.15688474199999997,100,99,keep
fine0,17,0,5,4,1,0.0,99,96,keep
fine0,19,span,6,53,1,0.14826256599999993,96,86,keep
coarse1,32,span,51,51,0,0.0,86,86,no_gain
coarse1,33,span,51,51,0,0.054909659699999946,86,86,no_gain
fine1,131,span,51,51,0,0.1568847419999999,86,86,no_gain
fine1,135,0,51,51,0,-0.07844237099999998,86,86,no_gain
fine1,137,span,51,51,0,0.07844237099999996,86,86,no_gain
fine1,106,1,0,48,2,0.46673793599999985,86,81,keep
fine0,77,1,50,46,2,0.35005345199999993,81,81,no_gain
fine1,114,span,50,46,0,-0.07844237099999998,81,73,keep
coarse1,33,span,2,49,2,0.6184277651999999,73,63,keep
fine0,32,0,8,54,1,0.07413128299999996,63,63,no_gain
fine1,15,1,8,54,0,-0.15688474199999997,63,62,keep
fine0,15,span,13,7,1,-0.14826256599999996,62,59,keep
fine1,116,1,2,60,2,0.4959090569999999,59,53,keep
fine0,32,0,10,63,1,0.07413128299999996,53,50,keep
fine1,16,span,15,64,0,-0.07844237099999998,50,46,keep
fine1,120,1,1,57,0,-0.15688474199999997,46,42,keep
fine1,18,span,12,69,0,0.07844237099999996,42,39,keep
fine1,17,0,18,71,0,0.0,39,37,keep
```
