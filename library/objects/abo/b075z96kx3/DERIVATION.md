# ABO B075Z96KX3: amazon brand – rivet mid-century industrial canvas set of 2 dining room kitchen chairs, height, grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 401.185 mm, settled 402.987 mm.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 49 → 26. Baseline covered scan area 0.8529778 of 0.8541958 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,133,0,25,25,1,-0.14977496999999998,49,41,keep
fine0,133,0,27,26,1,-0.14977496999999998,41,35,keep
fine0,134,1,28,51,1,-0.09984997999999999,35,32,keep
fine0,134,0,26,49,1,-0.09984997999999999,32,26,keep
```
