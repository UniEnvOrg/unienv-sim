# ABO B081H3Y5NW: amazonbasics classic puresoft pu-padded mid-back office computer desk chair with armrest - black

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 538.967 mm, settled 535.237 mm.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 64 → 48. Baseline covered scan area 2.5047155 of 2.5216867 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,3,3,0,-0.09164192099999999,64,64,no_gain
coarse1,31,span,3,3,0,-0.04582096049999998,64,64,no_gain
coarse1,32,span,3,3,0,0.0,64,64,no_gain
fine1,142,span,3,3,0,-0.065458515,64,64,no_gain
fine1,151,span,3,3,0,0.06545851499999998,64,64,no_gain
fine1,159,span,3,3,0,0.13091702999999996,64,64,no_gain
coarse1,30,span,2,2,0,-0.09164192099999999,64,64,no_gain
coarse1,31,span,2,2,0,-0.04582096049999998,64,64,no_gain
coarse1,32,span,2,2,0,0.0,64,64,no_gain
fine1,142,span,2,2,0,-0.065458515,64,64,no_gain
fine1,151,span,2,2,0,0.06545851499999998,64,64,no_gain
fine1,159,span,2,2,0,0.13091702999999996,64,64,no_gain
fine1,164,span,1,1,0,0.0,64,64,no_gain
fine1,165,span,1,1,0,0.06545851499999998,64,64,no_gain
fine1,166,span,1,1,0,0.13091702999999996,64,64,no_gain
fine1,164,span,0,0,0,0.0,64,64,no_gain
fine1,165,span,0,0,0,0.06545851499999998,64,64,no_gain
fine1,166,span,0,0,0,0.13091702999999996,64,64,no_gain
fine0,15,span,15,15,1,-0.123018562,64,61,keep
fine0,19,span,18,17,1,0.12301856199999996,61,55,keep
fine0,17,1,20,18,2,0.08040899624999999,55,51,keep
fine1,86,span,13,13,0,-0.065458515,51,48,keep
```
