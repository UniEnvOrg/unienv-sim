# ABO B081H43WV2: amazonbasics classic puresoft pu-padded mid-back office computer desk chair with armrest - brown

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 64 → 35. Baseline covered scan area 2.5047155 of 2.5216867 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,3,3,0,-0.09164192099999999,64,64,no_gain
coarse1,31,span,3,3,0,-0.04582096049999998,64,64,no_gain
coarse1,32,span,3,3,0,0.0,64,64,no_gain
fine1,142,span,3,3,0,-0.065458515,64,64,no_gain
fine1,151,span,3,3,0,0.06545851499999998,64,64,no_gain
fine1,159,span,3,3,0,0.13091702999999996,64,64,no_gain
coarse1,30,span,2,2,0,-0.09164192099999999,64,64,no_gain
coarse1,31,span,2,2,0,-0.04582096049999998,64,64,no_gain
coarse1,32,span,2,2,0,0.0,64,64,no_gain
fine1,142,span,2,2,0,-0.065458515,64,64,no_gain
fine1,151,span,2,2,0,0.06545851499999998,64,64,no_gain
fine1,159,span,2,2,0,0.13091702999999996,64,64,no_gain
fine1,164,span,1,1,0,0.0,64,64,no_gain
fine1,165,span,1,1,0,0.06545851499999998,64,64,no_gain
fine1,166,span,1,1,0,0.13091702999999996,64,64,no_gain
fine1,164,span,0,0,0,0.0,64,64,no_gain
fine1,165,span,0,0,0,0.06545851499999998,64,64,no_gain
fine1,166,span,0,0,0,0.13091702999999996,64,64,no_gain
fine0,15,span,15,15,1,-0.123018562,64,61,keep
fine0,19,span,18,17,1,0.12301856199999996,61,55,keep
fine0,17,1,20,18,2,0.08040899624999999,55,51,keep
fine1,86,span,13,13,0,-0.065458515,51,48,keep
depth-y,23205,early,2,2,0,-0.0019956864329268575,2882,2880,keep
depth-y,23376,early,4,3,0,0.02594392362804876,2880,1447,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: -y early 226.21 cm² (11.016%), +y early 224.62 cm² (10.938%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Representative 0.2.0: Reopen the cutouts under the chair arms.

Colour variant of objects/abo/b081h3y5nw@0.2.0 (sha256:d1de1b6369c0e6a94a5792f98b3bb4808531c49cf0e7e43d2dfe5180da4a96e3). Same glTF indices, vertex attributes (including UVs and normals), node transforms and primitive mode; visual OBJ numeric records checked identical. Uses its verified placement, collision and physical recipe. Base-colour atlas and ordered listing annotations from B081H43WV2. Per-package checks: ABO-horizontal-v2, ABO-depth6-v3 (analytic individual hull intersections), ABO-visual-sweep-v1 (12 mm radius sphere). Any earlier decomposition and depth logs refer to the representative recipe.
