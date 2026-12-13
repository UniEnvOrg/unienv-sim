# ABO B082SVPLZY: amazon brand – stone & beam sadie living room wingback accent chair, cream

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 250 → 11. Baseline covered scan area 5.2235670 of 5.2236359 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,45,span,9,9,0,0.0,250,174,keep
fine0,161,1,9,48,1,-0.2513312909999999,174,78,keep
fine0,126,1,11,49,1,-0.2513312909999999,78,48,keep
fine0,188,1,10,51,1,0.2513312909999999,48,33,keep
fine1,164,span,0,0,0,0.0,33,25,keep
fine0,42,1,26,21,1,-0.2513312909999999,25,25,no_gain
fine0,43,1,26,21,1,-0.16755419399999996,25,25,no_gain
fine0,47,1,26,21,1,0.1675541939999999,25,25,no_gain
fine0,48,1,26,21,1,0.2513312909999999,25,25,no_gain
fine1,47,span,26,21,0,0.1931673819999999,25,25,no_gain
fine1,48,span,26,21,0,0.2897510729999999,25,25,no_gain
fine1,164,span,49,44,0,0.0,25,23,keep
fine1,164,span,52,46,2,0.6239735099999998,23,17,keep
fine0,126,1,9,8,1,-0.2513312909999999,17,11,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.
