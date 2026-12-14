# ABO B082Q97534: beige upholstered sofa

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 24 → 23. Baseline covered scan area 20.2755474 of 20.3843234 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,238,1,1,1,2,0.8530949262499998,24,24,no_gain
fine0,245,1,1,1,2,0.8774690669999997,24,24,no_gain
fine0,252,1,1,1,2,0.9018432077499997,24,24,no_gain
fine0,259,1,1,1,2,0.9262173484999998,24,24,no_gain
fine1,220,0,1,1,2,0.7799725039999997,24,24,no_gain
fine1,227,0,1,1,2,0.8043466447499998,24,24,no_gain
fine1,234,0,1,1,2,0.8287207854999998,24,24,no_gain
fine0,265,1,14,14,2,0.9262173484999998,24,23,keep
fine1,249,1,14,48,2,0.8774690669999997,23,23,no_gain
fine1,256,span,14,48,2,0.9018432077499997,23,23,no_gain
fine1,256,span,10,10,2,0.9018432077499997,23,23,no_gain
fine1,262,span,10,10,2,0.9262173484999998,23,23,no_gain
fine1,242,1,0,0,2,0.8530949262499998,23,23,no_gain
fine0,246,1,12,12,2,0.8774690669999997,23,23,no_gain
fine0,243,1,5,5,2,0.8530949262499998,23,23,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b082q8n8by`. Separate package, not an alias.
