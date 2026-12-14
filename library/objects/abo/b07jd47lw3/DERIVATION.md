# ABO B07JD47LW3: grey sectional sofa

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 74 → 74. Baseline covered scan area 27.4525857 of 27.4525857 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,140,0,3,3,1,-0.7232041979999999,74,74,no_gain
fine0,141,0,3,3,1,-0.48213613199999994,74,74,no_gain
fine0,142,0,3,3,1,-0.24106806599999997,74,74,no_gain
fine0,143,0,3,3,1,0.0,74,74,no_gain
fine0,158,0,3,3,1,0.24106806599999991,74,74,no_gain
fine0,166,0,3,3,1,0.48213613199999983,74,74,no_gain
fine0,174,0,3,3,1,0.7232041979999999,74,74,no_gain
fine0,144,0,4,4,1,0.24106806599999991,74,74,no_gain
fine0,152,0,4,4,1,0.48213613199999983,74,74,no_gain
fine0,160,0,4,4,1,0.7232041979999999,74,74,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
