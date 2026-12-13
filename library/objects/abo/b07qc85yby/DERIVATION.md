# ABO B07QC85YBY: amazon brand – stone & beam modern upholstered high-back swivel chair, beige

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 181 → 50. Baseline covered scan area 2.1723233 of 2.1758813 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,0,0,2,0.7552801007999997,181,96,keep
fine0,125,1,0,48,2,0.4720500629999999,96,96,no_gain
fine0,129,1,0,48,2,0.49827506649999986,96,96,no_gain
fine0,136,1,0,48,2,0.5245000699999999,96,96,no_gain
fine0,143,1,0,48,2,0.5507250734999998,96,96,no_gain
fine0,150,1,0,48,2,0.5769500769999998,96,96,no_gain
fine0,157,1,0,48,2,0.6031750804999998,96,92,keep
fine0,157,1,1,51,1,0.0,92,91,keep
fine0,158,1,2,53,1,0.06196999499999997,91,87,keep
fine0,159,1,3,55,1,0.12393998999999994,87,83,keep
fine0,160,1,4,57,1,0.18590998499999997,83,79,keep
fine1,165,span,5,59,0,0.06399999599999998,79,70,keep
fine0,125,1,0,50,1,0.18590998499999997,70,50,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.
