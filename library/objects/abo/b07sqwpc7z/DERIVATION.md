# ABO B07SQWPC7Z: amazonbasics metal twin loft bed, easy assembly, black

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

61 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 13 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 61 (budget 64). Lost through-rays and signed premature hits: 174 → 29. Baseline covered scan area 9.3614470 of 10.0747196 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,3,span,0,0,2,0.16762681780000002,174,155,keep
coarse1,16,span,1,49,2,0.4126198592,155,123,keep
coarse1,29,span,2,51,2,0.6834016418000001,123,87,keep
coarse1,42,span,3,53,2,0.9283946832,87,61,keep
fine0,259,1,7,3,1,-0.590521986,61,57,keep
fine1,218,1,4,55,0,-0.27866091800000004,57,45,keep
fine0,260,0,10,4,1,-0.39368132400000005,45,44,keep
fine0,261,1,9,57,1,-0.19684066200000003,44,41,keep
fine0,262,0,12,61,1,0.0,41,38,keep
fine0,259,0,14,5,1,-0.590521986,38,42,no_gain
fine0,260,0,14,5,1,-0.39368132400000005,38,45,no_gain
fine0,261,0,14,5,1,-0.19684066200000003,38,45,no_gain
fine0,262,0,14,5,1,0.0,38,42,no_gain
fine1,263,0,14,5,0,0.13933045899999996,38,33,keep
depth-x,146283,early,13,65,1,0.5064546199375003,6664,5016,keep
depth+y,61751,early,6,1,2,0.7045995080185758,3629,2182,keep
depth-y,61751,early,8,2,2,0.7045995080185758,1829,382,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: -x early 496.20 cm² (6.748%), -y early 286.87 cm² (6.524%), +y early 286.87 cm² (6.524%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.
