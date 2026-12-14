# ABO B07HZ751LZ: amazon brand – stone & beam blaine modern sleeper sofa bed, 78"w, light grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 58 → 18. Baseline covered scan area 15.0898841 of 15.0898841 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,185,1,0,0,0,0.0,58,58,no_gain
fine1,186,1,0,0,0,0.09114758999999996,58,58,no_gain
fine1,187,1,0,0,0,0.18229517999999992,58,58,no_gain
fine1,188,1,0,0,0,0.27344276999999995,58,58,no_gain
fine1,191,1,0,0,0,-0.09114758999999999,58,57,keep
fine1,185,0,2,1,0,0.0,57,57,no_gain
fine1,186,0,2,1,0,0.09114758999999996,57,57,no_gain
fine1,187,0,2,1,0,0.18229517999999992,57,57,no_gain
fine1,188,0,2,1,0,0.27344276999999995,57,57,no_gain
fine1,191,0,2,1,0,-0.09114758999999999,57,56,keep
fine1,192,0,11,9,0,0.0,56,40,keep
fine1,192,0,10,8,0,0.0,40,18,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Colour variant of objects/abo/b07hz6sc9h@0.1.0 (sha256:b5efcdde0b346f0d68ab02ddcf29ee9c679770c5bb4fafebaf373dfeb41cf6f8). Same glTF indices, vertex attributes (including UVs and normals), node transforms and primitive mode; visual OBJ numeric records checked identical. Uses its verified placement, collision and physical recipe. Base-colour atlas and ordered listing annotations from B07HZ751LZ. Per-package checks: ABO-horizontal-v2, ABO-depth6-v3 (analytic individual hull intersections), ABO-visual-sweep-v1 (12 mm radius sphere). Any earlier decomposition and depth logs refer to the representative recipe.
