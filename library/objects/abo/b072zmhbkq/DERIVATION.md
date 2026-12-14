# ABO B072ZMHBKQ: brown side table

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

35 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 35 (budget 64). Lost through-rays and signed premature hits: 147 → 147. Baseline covered scan area 1.4127834 of 1.4131931 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,224,span,2,2,0,-0.111,147,147,no_gain
fine1,225,span,2,2,0,-0.074,147,147,no_gain
fine1,226,span,2,2,0,-0.037,147,147,no_gain
fine1,227,span,2,2,0,0.0,147,147,no_gain
fine1,228,span,2,2,0,0.03699999999999999,147,147,no_gain
fine1,229,span,2,2,0,0.07399999999999998,147,147,no_gain
fine1,230,span,2,2,0,0.111,147,147,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
