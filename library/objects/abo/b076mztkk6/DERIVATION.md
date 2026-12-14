# ABO B076MZTKK6: grey office chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

57 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 9 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 57 (budget 64). Lost through-rays and signed premature hits: 113 → 35. Baseline covered scan area 1.3263672 of 1.3270286 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,3,span,6,6,2,0.1191564023,113,102,keep
coarse0,1,span,5,5,2,0.1191564023,102,85,keep
fine0,32,span,10,8,2,0.11457346375,85,79,keep
coarse1,20,span,9,7,0,0.042860034699999994,79,70,keep
fine0,41,0,13,9,1,0.192233598,70,59,keep
fine0,57,span,8,49,1,-0.12815573200000002,59,51,keep
fine0,57,span,6,51,1,-0.12815573200000002,51,44,keep
fine0,39,0,14,53,2,0.1374881565,44,43,keep
fine0,39,span,12,55,2,0.1374881565,43,35,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
