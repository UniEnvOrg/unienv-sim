# ABO B01DN7NFRG: high-back executive chair for big and tall users; commercial-grade components; supports up to 350 pounds

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 576.031 mm, settled 571.022 mm.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 121 → 37. Baseline covered scan area 5.1474480 of 5.1623923 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,span,0,0,1,-0.20764498199999998,121,120,keep
fine0,15,0,1,49,1,-0.138429988,120,114,keep
fine0,16,span,2,51,1,-0.069214994,114,106,keep
fine0,17,1,3,53,1,0.0,106,104,keep
fine0,18,span,4,55,1,0.06921499399999997,104,94,keep
coarse1,31,span,14,9,0,-0.05245099789999996,94,93,keep
coarse0,26,span,13,8,2,0.6327139575999999,93,91,keep
coarse1,31,span,16,59,2,0.6327139575999999,91,87,keep
fine1,113,0,13,60,0,-0.14985999399999997,87,87,no_gain
fine1,121,0,13,60,0,-0.07492999699999998,87,70,keep
fine0,19,span,5,57,1,0.13842998799999995,70,67,keep
fine0,20,0,6,67,1,0.20764498199999998,67,67,no_gain
fine0,33,1,6,67,1,0.13842998799999995,67,,degenerate
fine1,17,span,6,67,0,0.0,67,62,keep
fine1,17,span,0,48,0,0.0,62,61,keep
fine1,18,span,2,50,0,0.07492999699999997,61,52,keep
fine1,14,span,5,54,0,-0.22478999099999994,52,49,keep
fine1,121,1,21,58,2,0.5372099639999999,49,43,keep
fine1,154,span,32,17,2,0.6864349539999999,43,37,keep
```
