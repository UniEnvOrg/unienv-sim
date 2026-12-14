# ABO B07TZRL8DW: tan bar stool

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 44 → 44 (budget 64). Lost through-rays and signed premature hits: 7 → 7. Baseline covered scan area 1.8639290 of 1.8643187 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,182,0,21,21,0,-0.140969997,7,7,no_gain
fine1,183,0,21,21,0,-0.09397999800000001,7,7,no_gain
fine1,184,0,21,21,0,-0.046989999000000005,7,7,no_gain
fine1,185,0,21,21,0,0.0,7,7,no_gain
fine1,186,0,22,22,0,0.04698999899999999,7,7,no_gain
fine1,187,0,22,22,0,0.09397999799999998,7,7,no_gain
fine1,188,0,22,22,0,0.140969997,7,7,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b7b5nzh`. Separate package, not an alias.
