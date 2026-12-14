# ABO B07L3WRJ6R: amazonbasics classic office desk computer chair - adjustable, swiveling, ultra-soft microfiber - light beige, lumbar support

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 492.833 mm, settled 503.495 mm.

## Guided split log

Bounded convex hulls: 48 → 59 (budget 64). Lost through-rays and signed premature hits: 103 → 33. Baseline covered scan area 3.7416256 of 3.7436131 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,3,3,0,-0.10134599439999997,103,102,keep
coarse1,30,span,5,4,0,-0.10134599439999997,102,89,keep
fine1,108,1,9,7,0,0.0,89,84,keep
fine1,108,0,8,6,0,0.0,84,62,keep
fine0,7,0,0,0,1,-0.20002500599999995,62,59,keep
fine0,8,0,1,57,1,-0.13335000399999997,59,55,keep
fine0,8,1,4,2,1,-0.13335000399999997,55,53,keep
fine0,9,1,5,61,1,-0.06667500199999998,53,51,keep
fine0,9,0,2,59,1,-0.06667500199999998,51,45,keep
fine0,10,1,7,63,1,0.0,45,40,keep
coarse1,33,span,10,49,0,0.050672997200000014,40,40,no_gain
coarse1,34,span,10,49,0,0.10134599439999997,40,40,no_gain
fine1,144,span,10,49,0,0.07238999599999996,40,40,no_gain
fine1,150,span,10,49,0,0.0,40,40,no_gain
coarse1,33,span,12,51,0,0.050672997200000014,40,40,no_gain
coarse1,34,span,12,51,0,0.10134599439999997,40,40,no_gain
fine1,144,span,12,51,0,0.07238999599999996,40,40,no_gain
fine1,150,span,12,51,0,0.0,40,40,no_gain
fine0,10,1,3,65,1,0.0,40,40,no_gain
fine1,7,span,3,65,0,-0.21716998799999992,40,33,keep
```

Colour variant of objects/abo/b07l3mkrfc@0.1.0 (sha256:a219fad76f87eebbadeb1f98b7ad4a7fe7ddca9c3a796ae869dbb3cf1f85b942). Same glTF indices, vertex attributes (including UVs and normals), node transforms and primitive mode; visual OBJ numeric records checked identical. Uses its verified placement, collision and physical recipe. Base-colour atlas and ordered listing annotations from B07L3WRJ6R. Per-package checks: ABO-horizontal-v2, ABO-depth6-v3 (analytic individual hull intersections), ABO-visual-sweep-v1 (12 mm radius sphere). Any earlier decomposition and depth logs refer to the representative recipe.
