# ABO B082VFZD5K: amazon brand - ravenna home archer steel-framed outdoor patio dining chairs, set of 2, gray

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 16 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 207 → 58. Baseline covered scan area 1.5413465 of 1.5427746 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,40,span,11,11,1,-0.20127099299999998,207,179,keep
coarse0,50,span,21,20,2,0.6400799999999999,179,167,keep
fine0,207,0,22,51,2,0.6667499999999998,167,166,keep
fine0,207,0,23,53,2,0.6667499999999998,166,,degenerate
fine0,215,0,23,53,2,0.6889749999999998,166,165,keep
fine0,176,0,12,49,2,0.5778499999999999,165,159,keep
coarse1,28,span,26,21,2,0.4711699999999999,159,141,keep
fine0,222,0,25,55,2,0.7111999999999997,141,141,no_gain
fine0,228,0,25,55,2,0.7334249999999998,141,131,keep
fine0,183,0,13,57,1,-0.11501199599999999,131,111,keep
coarse1,28,span,6,6,2,0.4711699999999999,111,95,keep
fine0,237,0,28,61,1,0.17251799399999998,95,88,keep
fine0,98,0,19,15,1,-0.17251799399999998,88,80,keep
fine0,185,0,15,63,2,0.6000749999999998,80,80,no_gain
fine0,191,0,15,63,2,0.6222999999999999,80,78,keep
fine0,243,0,30,66,2,0.7778749999999999,78,74,keep
fine0,198,0,16,71,1,-0.057505997999999996,74,68,keep
coarse1,15,span,4,4,2,0.28447999999999996,68,68,no_gain
fine1,56,span,4,4,2,0.20002499999999993,68,68,no_gain
fine1,63,span,4,4,2,0.22224999999999992,68,68,no_gain
fine1,70,span,4,4,2,0.24447499999999991,68,68,no_gain
coarse1,15,span,5,5,2,0.28447999999999996,68,68,no_gain
fine1,56,span,5,5,2,0.20002499999999993,68,68,no_gain
fine1,63,span,5,5,2,0.22224999999999992,68,68,no_gain
fine1,70,span,5,5,2,0.24447499999999991,68,68,no_gain
fine0,207,0,29,54,1,0.05750599799999998,68,62,keep
fine0,161,0,36,59,1,-0.17251799399999998,62,58,keep
```

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
