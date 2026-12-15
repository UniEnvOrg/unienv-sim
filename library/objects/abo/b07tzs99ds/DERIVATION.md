# ABO B07TZS99DS: amazon brand – stone & beam alaina contemporary high-back swivel seat counter stool, beige

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

46 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 44 → 46 (budget 64). Lost through-rays and signed premature hits: 13 → 10. Baseline covered scan area 2.0023178 of 2.0027197 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,182,0,23,23,0,-0.140699991,13,13,no_gain
fine1,183,0,23,23,0,-0.093799994,13,13,no_gain
fine1,184,0,23,23,0,-0.046899997,13,13,no_gain
fine1,185,0,23,23,0,0.0,13,13,no_gain
fine1,186,0,5,5,0,0.046899996999999985,13,13,no_gain
fine1,187,0,5,5,0,0.09379999399999997,13,13,no_gain
fine1,188,0,5,5,0,0.140699991,13,13,no_gain
fine0,193,1,39,39,1,0.05587999799999999,13,13,no_gain
fine0,193,0,0,0,1,0.05587999799999999,13,13,no_gain
fine0,208,1,1,1,2,0.7429499475,13,12,keep
fine0,208,0,4,3,2,0.7429499475,12,10,keep
```

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07b7b1hcm`. The render and geometry use this listing’s own scan.
