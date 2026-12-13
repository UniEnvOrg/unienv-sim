# ABO B07TD48CNZ: set of 2 dining chairs.

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 31 → 22. Baseline covered scan area 1.1072176 of 1.1073955 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,19,span,2,2,2,0.27199993919999993,31,27,keep
coarse0,19,span,3,49,2,0.27199993919999993,27,,degenerate
fine0,87,span,3,49,2,0.27624993824999994,27,27,no_gain
fine0,94,span,3,49,2,0.2974999334999999,27,27,no_gain
fine0,108,span,3,49,2,0.3399999239999999,27,27,no_gain
fine0,115,span,3,49,2,0.3612499192499999,27,27,no_gain
fine0,122,span,3,49,2,0.3824999144999999,27,27,no_gain
fine0,129,0,3,49,2,0.4037499097499999,27,27,no_gain
fine0,87,1,7,6,2,0.27624993824999994,27,27,no_gain
fine0,94,span,7,6,2,0.2974999334999999,27,27,no_gain
fine0,108,span,7,6,2,0.3399999239999999,27,27,no_gain
fine0,115,span,7,6,2,0.3612499192499999,27,27,no_gain
fine0,122,span,7,6,2,0.3824999144999999,27,27,no_gain
fine0,129,span,7,6,2,0.4037499097499999,27,27,no_gain
fine1,164,span,1,1,0,0.0,27,26,keep
fine1,164,span,0,0,0,0.0,26,24,keep
fine0,80,0,4,48,1,0.0,24,22,keep
```
