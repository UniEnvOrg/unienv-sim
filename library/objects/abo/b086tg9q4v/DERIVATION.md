# ABO B086TG9Q4V: black metal platform bed

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 42 → 48 (budget 64). Lost through-rays and signed premature hits: 20 → 9. Baseline covered scan area 13.7228401 of 13.7310760 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,147,span,7,7,1,-0.6185999399999998,20,18,keep
fine0,148,span,8,43,1,-0.41239995999999995,18,16,keep
fine0,149,span,9,45,1,-0.20619997999999998,16,13,keep
fine0,150,0,10,47,1,0.0,13,11,keep
fine0,151,0,11,49,1,0.20619997999999992,11,11,no_gain
fine0,152,0,11,49,1,0.41239995999999984,11,11,no_gain
fine0,153,0,11,49,1,0.6185999399999998,11,11,no_gain
fine1,153,0,11,49,0,0.457199976,11,11,no_gain
fine1,149,0,7,42,0,-0.152399992,11,11,no_gain
fine1,150,0,7,42,0,0.0,11,11,no_gain
fine1,151,0,7,42,0,0.15239999199999998,11,10,keep
fine1,147,0,9,44,0,-0.457199976,10,9,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
