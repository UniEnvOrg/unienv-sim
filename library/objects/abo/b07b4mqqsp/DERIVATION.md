# ABO B07B4MQQSP: amazon brand – stone & beam modern tufted ottoman, beige

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 5 → 12 (budget 64). Lost through-rays and signed premature hits: 36 → 9. Baseline covered scan area 3.6840387 of 3.6840387 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,span,0,0,1,-0.30847707,36,39,no_gain
fine0,15,span,0,0,1,-0.20565138000000005,36,39,no_gain
fine0,16,span,0,0,1,-0.10282569000000003,36,39,no_gain
fine0,17,span,0,0,1,0.0,36,36,no_gain
fine0,18,span,0,0,1,0.10282569,36,36,no_gain
fine0,19,span,0,0,1,0.20565138,36,36,no_gain
fine0,20,span,0,0,1,0.30847707,36,36,no_gain
fine1,14,span,0,0,0,-0.30854856,36,30,keep
fine0,14,span,0,5,1,-0.30847707,30,30,no_gain
fine0,15,span,0,5,1,-0.20565138000000005,30,30,no_gain
fine0,16,span,0,5,1,-0.10282569000000003,30,30,no_gain
fine0,17,span,0,5,1,0.0,30,27,keep
fine0,14,span,2,6,1,-0.30847707,27,35,no_gain
fine0,15,span,2,6,1,-0.20565138000000005,27,35,no_gain
fine0,16,span,2,6,1,-0.10282569000000003,27,32,no_gain
fine1,18,span,2,6,0,0.10284951999999999,27,21,keep
fine0,14,span,3,10,1,-0.30847707,21,27,no_gain
fine0,15,span,3,10,1,-0.20565138000000005,21,27,no_gain
fine0,16,span,3,10,1,-0.10282569000000003,21,24,no_gain
fine1,20,span,3,10,0,0.30854856,21,18,keep
fine0,18,span,1,8,1,0.10282569,18,15,keep
fine0,14,span,0,7,1,-0.30847707,15,15,no_gain
fine0,15,span,0,7,1,-0.20565138000000005,15,15,no_gain
fine0,16,span,0,7,1,-0.10282569000000003,15,15,no_gain
fine0,14,span,5,12,1,-0.30847707,15,21,no_gain
fine0,15,span,5,12,1,-0.20565138000000005,15,20,no_gain
fine0,16,span,5,12,1,-0.10282569000000003,15,18,no_gain
fine0,19,span,2,14,1,0.20565138,15,12,keep
fine0,20,span,3,16,2,0.032948184,12,9,keep
```
