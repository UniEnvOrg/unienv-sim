# ABO B0853NR959: amazon brand – rivet rione modern upholstered swivel chair with rounded back, 30.3"w, stucco

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

33 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 417.641 mm, settled 413.880 mm.

## Guided split log

Bounded convex hulls: 27 → 33 (budget 64). Lost through-rays and signed premature hits: 37 → 14. Baseline covered scan area 4.5497034 of 4.5497034 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,160,0,18,18,2,0.44327230125,37,37,no_gain
fine1,167,0,18,18,2,0.46254501,37,37,no_gain
fine1,174,0,18,18,2,0.48181771875,37,36,keep
fine1,8,span,6,6,0,-0.15815719800000003,36,32,keep
fine0,8,span,5,5,1,-0.162995082,32,29,keep
fine0,9,0,8,30,1,-0.081497541,29,24,keep
fine1,181,0,22,28,2,0.5010904275,24,24,no_gain
fine1,188,0,22,28,2,0.52036313625,24,24,no_gain
fine1,195,0,22,28,2,0.539635845,24,24,no_gain
fine1,202,0,22,28,2,0.55890855375,24,24,no_gain
fine1,209,0,22,28,2,0.5781812625,24,24,no_gain
fine1,216,0,22,28,2,0.59745397125,24,24,no_gain
fine1,223,0,22,28,2,0.61672668,24,24,no_gain
fine1,230,0,22,28,2,0.63599938875,24,24,no_gain
fine1,237,0,22,28,2,0.6552720975,24,23,keep
fine1,181,0,22,35,0,0.237235797,23,14,keep
```

Colour variant of objects/abo/b0853n8t7m@0.1.0 (sha256:6a7bce561991103da35b3e1fc5a5b8d83d45a18fc493686ca12e4deafde401e7). Same glTF indices, vertex attributes (including UVs and normals), node transforms and primitive mode; visual OBJ numeric records checked identical. Uses its verified placement, collision and physical recipe. Base-colour atlas and ordered listing annotations from B0853NR959. Upholstery material class follows this listing rather than the representative. Per-package checks: ABO-horizontal-v2, ABO-depth6-v3 (analytic individual hull intersections), ABO-visual-sweep-v1 (12 mm radius sphere). Any earlier decomposition and depth logs refer to the representative recipe.
