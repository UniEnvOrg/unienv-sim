# ABO B07KWZH5PV: amazonbasics high-back executive swivel office desk chair with ribbed puresoft upholstery - grey, lumbar support, modern style

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 265 → 46. Baseline covered scan area 2.3885896 of 2.4187612 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,28,span,6,6,2,0.6089669737,265,249,keep
coarse1,28,span,5,5,2,0.6089669737,249,134,keep
coarse1,30,span,13,11,0,-0.09338055159999997,134,133,keep
coarse1,30,span,15,12,0,-0.09338055159999997,133,107,keep
coarse1,32,span,14,53,2,0.6089669737,107,107,no_gain
fine1,123,1,14,53,2,0.5170474304999999,107,106,keep
coarse1,32,span,17,55,2,0.6089669737,106,97,keep
coarse1,32,span,15,57,0,0.0,97,90,keep
coarse1,33,span,16,61,2,0.6089669737,90,76,keep
fine1,158,span,20,59,0,0.06670039399999997,76,70,keep
fine1,112,span,5,50,0,-0.20010118199999996,70,70,no_gain
fine1,127,span,5,50,0,-0.13340078799999996,70,70,no_gain
fine1,128,span,5,50,0,-0.06670039399999998,70,70,no_gain
fine1,129,span,5,50,0,0.0,70,70,no_gain
fine1,112,span,7,48,0,-0.20010118199999996,70,70,no_gain
fine1,127,span,7,48,0,-0.13340078799999996,70,70,no_gain
fine1,128,span,7,48,0,-0.06670039399999998,70,70,no_gain
fine1,129,span,7,48,0,0.0,70,70,no_gain
fine1,159,span,17,63,0,0.13340078799999994,70,70,no_gain
fine1,165,span,17,63,0,0.06670039399999997,70,67,keep
fine1,169,span,10,8,0,-0.13340078799999996,67,67,no_gain
fine1,170,span,10,8,0,-0.06670039399999998,67,67,no_gain
fine1,171,span,10,8,0,0.0,67,67,no_gain
fine1,172,span,10,8,0,0.06670039399999997,67,67,no_gain
fine1,169,span,9,7,0,-0.13340078799999996,67,67,no_gain
fine1,170,span,9,7,0,-0.06670039399999998,67,67,no_gain
fine1,171,span,9,7,0,0.0,67,67,no_gain
fine1,172,span,9,7,0,0.06670039399999997,67,67,no_gain
fine0,91,0,52,42,1,-0.20369780999999995,67,61,keep
fine0,100,span,4,4,1,-0.06789927,61,58,keep
fine1,159,span,19,67,2,0.6606717167499999,58,58,no_gain
fine1,166,span,19,67,2,0.6893965739999999,58,58,no_gain
fine1,159,span,23,65,2,0.6606717167499999,58,58,no_gain
fine1,166,span,23,65,2,0.6893965739999999,58,58,no_gain
fine0,17,1,30,19,2,0.08617457174999998,58,54,keep
fine0,19,span,28,17,1,0.13579853999999994,54,51,keep
fine0,15,span,30,18,1,-0.13579854,51,48,keep
fine0,14,0,26,15,1,-0.20369780999999995,48,46,keep
```

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07kxf19fn`. The render and geometry use this listing’s own scan.
