# ABO B075X463MJ: amazon brand – rivet modern oversized upholstered square ottoman, platinum

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

20 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 14 → 20 (budget 64). Lost through-rays and signed premature hits: 34 → 14. Baseline covered scan area 2.8500450 of 2.8500450 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,105,0,4,4,1,-0.294479862,34,29,keep
fine0,105,0,5,15,1,-0.294479862,29,,degenerate
fine0,106,0,5,15,1,-0.196319908,29,29,no_gain
fine0,107,0,5,15,1,-0.098159954,29,25,keep
fine0,108,1,6,17,1,0.0,25,23,keep
fine0,108,1,7,19,1,0.0,23,,degenerate
fine0,109,1,7,19,1,0.09815995399999997,23,19,keep
fine0,110,1,8,21,1,0.19631990799999993,19,18,keep
fine0,111,1,9,23,1,0.294479862,18,18,no_gain
fine1,106,span,9,23,0,-0.19455728000000003,18,14,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.
