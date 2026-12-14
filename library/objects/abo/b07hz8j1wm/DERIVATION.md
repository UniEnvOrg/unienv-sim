# ABO B07HZ8J1WM: amazon brand – stone & beam clayton reclining contemporary leather living-room chair, 30"w, black

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 33 → 10. Baseline covered scan area 5.4559676 of 5.4559676 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,77,span,6,6,2,0.32467524899999994,33,31,keep
fine1,77,0,8,7,2,0.32467524899999994,31,27,keep
fine0,35,1,23,21,1,-0.22859719799999995,27,19,keep
fine0,36,1,24,53,1,-0.15239813199999996,19,19,no_gain
fine0,37,1,24,53,1,-0.07619906599999998,19,19,no_gain
fine0,38,1,24,53,1,0.0,19,18,keep
fine0,35,1,22,20,1,-0.22859719799999995,18,17,keep
fine1,91,0,9,51,2,0.3787877904999999,17,15,keep
fine1,91,0,7,49,2,0.3787877904999999,15,11,keep
fine0,39,1,28,55,1,0.07619906599999997,11,11,no_gain
fine0,40,1,28,55,1,0.15239813199999994,11,11,no_gain
fine0,41,1,28,55,1,0.22859719799999995,11,11,no_gain
fine0,36,1,25,57,1,-0.15239813199999996,11,10,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Colour variant of objects/abo/b07hz7hp3w@0.1.0 (sha256:9dcce678c8018e2ef91ae12d8dd4648d3a3b9e4eea9ff67e13a963f6eab48146). Same glTF indices, vertex attributes (including UVs and normals), node transforms and primitive mode; visual OBJ numeric records checked identical. Uses its verified placement, collision and physical recipe. Base-colour atlas and ordered listing annotations from B07HZ8J1WM. Per-package checks: ABO-horizontal-v2, ABO-depth6-v3 (analytic individual hull intersections), ABO-visual-sweep-v1 (12 mm radius sphere). Any earlier decomposition and depth logs refer to the representative recipe.
