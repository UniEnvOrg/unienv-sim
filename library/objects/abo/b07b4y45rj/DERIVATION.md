# ABO B07B4Y45RJ: headboards & footboards

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Probe grid offset: [0, 0]; XY (m): [0.0, 0.0]. Visual target 604.230 mm, settled 603.941 mm.

## Guided split log

Bounded convex hulls: 11 → 15 (budget 64). Lost through-rays and signed premature hits: 161 → 28. Baseline covered scan area 5.1770852 of 5.1828200 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,2,span,2,2,2,0.0785617144,161,161,no_gain
fine0,14,span,2,2,2,0.045324065999999996,161,161,no_gain
fine0,21,span,2,2,2,0.060432087999999995,161,161,no_gain
fine0,28,span,2,2,2,0.07554011,161,161,no_gain
fine0,35,span,2,2,2,0.09064813199999999,161,161,no_gain
fine0,42,span,2,2,2,0.10575615399999999,161,161,no_gain
fine0,49,span,2,2,2,0.12086417599999998,161,161,no_gain
fine0,56,span,2,2,2,0.135972198,161,161,no_gain
fine0,63,span,2,2,2,0.15108021999999996,161,161,no_gain
fine0,70,span,2,2,2,0.16618824199999996,161,161,no_gain
fine1,27,0,2,2,0,0.184150287,161,145,keep
coarse0,10,span,4,3,2,0.0785617144,145,145,no_gain
fine0,27,span,4,3,2,0.060432087999999995,145,145,no_gain
fine0,34,span,4,3,2,0.07554011,145,145,no_gain
fine0,41,span,4,3,2,0.09064813199999999,145,145,no_gain
fine0,48,span,4,3,2,0.10575615399999999,145,145,no_gain
fine0,55,span,4,3,2,0.12086417599999998,145,145,no_gain
fine0,61,span,4,3,2,0.135972198,145,145,no_gain
fine0,68,span,4,3,2,0.15108021999999996,145,145,no_gain
fine0,75,span,4,3,2,0.16618824199999996,145,145,no_gain
fine1,27,0,4,3,0,0.184150287,145,118,keep
coarse0,2,span,0,0,2,0.0785617144,118,119,no_gain
fine0,14,span,0,0,2,0.045324065999999996,118,119,no_gain
fine0,21,span,0,0,2,0.060432087999999995,118,119,no_gain
fine0,28,span,0,0,2,0.07554011,118,119,no_gain
fine0,35,span,0,0,2,0.09064813199999999,118,119,no_gain
fine0,42,span,0,0,2,0.10575615399999999,118,119,no_gain
fine0,49,span,0,0,2,0.12086417599999998,118,119,no_gain
fine0,56,span,0,0,2,0.135972198,118,119,no_gain
fine0,63,span,0,0,2,0.15108021999999996,118,119,no_gain
fine0,70,0,0,0,2,0.16618824199999996,118,119,no_gain
fine1,21,0,0,0,0,-0.184150287,118,83,keep
coarse0,10,span,2,1,2,0.0785617144,83,84,no_gain
fine0,27,0,2,1,2,0.060432087999999995,83,84,no_gain
fine0,34,span,2,1,2,0.07554011,83,84,no_gain
fine0,41,span,2,1,2,0.09064813199999999,83,84,no_gain
fine0,48,span,2,1,2,0.10575615399999999,83,84,no_gain
fine0,55,span,2,1,2,0.12086417599999998,83,84,no_gain
fine0,61,span,2,1,2,0.135972198,83,84,no_gain
fine0,68,span,2,1,2,0.15108021999999996,83,84,no_gain
fine0,75,span,2,1,2,0.16618824199999996,83,84,no_gain
fine1,21,0,2,1,0,-0.184150287,83,28,keep
```
