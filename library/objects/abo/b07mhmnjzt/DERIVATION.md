# ABO B07MHMNJZT: tan table lamp

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 8 → 14 (budget 64). Lost through-rays and signed premature hits: 226 → 68. Baseline covered scan area 0.3503102 of 0.3503102 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,3,span,1,1,2,0.059190565199999996,226,128,keep
coarse0,17,span,2,9,2,0.1456998528,128,76,keep
fine0,86,0,3,11,1,-0.020822601000000003,76,76,no_gain
fine0,88,0,3,11,1,0.020822600999999996,76,76,no_gain
fine1,86,0,3,11,0,-0.020822596,76,76,no_gain
fine1,88,0,3,11,0,0.020822595999999995,76,76,no_gain
fine0,37,span,2,10,1,-0.020822601000000003,76,76,no_gain
fine0,39,span,2,10,1,0.020822600999999996,76,76,no_gain
fine1,37,span,2,10,0,-0.020822596,76,76,no_gain
fine1,39,span,2,10,0,0.020822595999999995,76,76,no_gain
fine0,8,0,1,8,1,-0.041645202000000006,76,74,keep
fine0,12,0,2,13,1,0.04164520199999999,74,72,keep
fine1,8,0,2,14,0,-0.041645192,72,70,keep
fine1,12,0,3,17,0,0.04164519199999999,70,68,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07mbfd87n`. Separate package, not an alias.
