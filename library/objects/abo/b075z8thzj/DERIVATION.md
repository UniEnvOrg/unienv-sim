# ABO B075Z8THZJ: amazon brand – rivet mid-century modern microfiber dining chair, 2-pack, brown

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 614 → 69. Baseline covered scan area 0.9848820 of 0.9851017 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,43,span,24,24,1,-0.0784632072,614,555,keep
coarse0,46,span,25,49,1,0.0392316036,555,495,keep
fine0,63,1,0,0,1,-0.168135444,495,444,keep
fine0,63,0,3,2,1,-0.168135444,444,358,keep
coarse0,48,span,28,51,2,0.5899499424,358,322,keep
fine0,0,1,11,9,1,-0.168135444,322,286,keep
fine0,0,0,10,8,1,-0.168135444,286,226,keep
fine0,82,1,1,53,1,0.11209029599999998,226,191,keep
fine0,82,0,5,55,1,0.11209029599999998,191,134,keep
fine0,1,1,15,59,1,-0.112090296,134,129,keep
fine0,1,0,13,61,1,-0.112090296,129,119,keep
fine0,2,1,17,67,1,-0.056045148,119,113,keep
fine0,2,0,14,69,1,-0.056045148,113,103,keep
fine1,168,0,36,56,0,-0.143809863,103,85,keep
fine0,3,1,19,71,1,0.0,85,79,keep
fine0,3,0,15,73,1,0.0,79,69,keep
```

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
