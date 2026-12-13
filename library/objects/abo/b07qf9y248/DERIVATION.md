# ABO B07QF9Y248: amazon brand – rivet modern upholstered swivel office chair, gray

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 10 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 178 → 44. Baseline covered scan area 1.9894211 of 1.9912268 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,161,1,13,13,1,-0.19047109199999995,178,128,keep
fine0,173,1,14,49,1,0.12698072799999996,128,86,keep
fine0,15,span,7,7,1,-0.126980728,86,71,keep
fine0,195,1,16,51,2,0.5820417749999999,71,64,keep
fine0,23,span,8,53,1,-0.063490364,64,59,keep
fine1,208,span,18,55,0,0.11453951599999994,59,59,no_gain
fine1,214,span,18,55,0,0.05726975799999997,59,59,no_gain
fine1,220,span,18,55,0,0.0,59,59,no_gain
fine1,233,span,18,55,0,-0.05726975799999998,59,59,no_gain
fine1,253,span,18,55,0,-0.11453951599999997,59,59,no_gain
fine1,208,span,15,48,0,0.11453951599999994,59,59,no_gain
fine1,214,span,15,48,0,0.05726975799999997,59,59,no_gain
fine1,220,span,15,48,0,0.0,59,59,no_gain
fine1,233,span,15,48,0,-0.05726975799999998,59,59,no_gain
fine1,253,span,15,48,0,-0.11453951599999997,59,59,no_gain
fine0,25,span,9,57,1,0.06349036399999998,59,52,keep
fine0,21,span,3,3,1,-0.19047109199999995,52,44,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.
