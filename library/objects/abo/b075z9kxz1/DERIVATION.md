# ABO B075Z9KXZ1: amazon brand – stone & beam miramar elm wood cutout side end table, natural

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

38 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 10 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 549.691 mm, settled 550.272 mm.

## Guided split log

Bounded convex hulls: 28 → 38 (budget 64). Lost through-rays and signed premature hits: 261 → 20. Baseline covered scan area 1.9407800 of 1.9407800 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,41,span,2,2,1,-0.14767292399999998,261,248,keep
coarse0,49,span,3,29,1,0.147672924,248,232,keep
coarse1,40,span,3,30,0,-0.184591155,232,116,keep
coarse1,48,span,4,33,0,0.11075469300000004,116,95,keep
fine1,210,0,2,28,0,-0.15822099,95,88,keep
fine1,210,0,7,31,0,-0.15822099,88,65,keep
fine1,220,0,3,37,0,0.0,65,64,keep
fine1,220,0,9,39,0,0.0,64,50,keep
fine0,106,span,11,3,2,0.220225572,50,35,keep
fine0,110,span,13,4,2,0.220225572,35,20,keep
```
