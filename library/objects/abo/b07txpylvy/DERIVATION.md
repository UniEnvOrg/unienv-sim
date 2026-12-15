# ABO B07TXPYLVY: amazon brand – rivet malida mid-century modern open back swivel kitchen counter stool, navy velvet

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

39 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 14 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 25 → 39 (budget 64). Lost through-rays and signed premature hits: 155 → 15. Baseline covered scan area 1.9057051 of 1.9059223 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,51,span,4,4,1,0.2351352024,155,154,keep
coarse1,42,span,4,25,0,-0.1154811,154,128,keep
coarse1,44,span,5,28,2,0.6765895007999999,128,97,keep
fine0,219,span,6,30,1,-0.055984572,97,84,keep
fine0,227,span,7,32,1,0.0,84,81,keep
fine0,228,span,8,34,2,0.7752588029999999,81,72,keep
fine0,219,span,4,27,1,-0.055984572,72,59,keep
fine0,227,span,5,38,2,0.7752588029999999,59,40,keep
fine1,202,0,10,35,0,0.164973,40,35,keep
fine1,207,span,10,41,0,0.05499099999999999,35,26,keep
fine0,236,span,13,36,2,0.7987514939999999,26,23,keep
fine1,212,0,15,26,0,-0.054991000000000005,23,21,keep
fine1,208,span,11,44,0,0.10998199999999998,21,17,keep
fine1,214,0,17,48,0,0.05499099999999999,17,15,keep
```

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b075ymn19p`. The render and geometry use this listing’s own scan.
