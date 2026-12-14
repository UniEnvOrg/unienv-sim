# ABO B07MQD1ZZD: silver metal bed

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 21 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 59 (budget 64). Lost through-rays and signed premature hits: 83 → 24. Baseline covered scan area 37.7840541 of 37.8227974 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,238,0,19,19,0,-0.6925676820000001,83,79,keep
fine1,239,0,20,49,0,-0.46171178800000007,79,79,no_gain
fine1,241,0,20,49,0,0.0,79,77,keep
fine1,205,1,22,20,0,-0.23085589400000003,77,56,keep
fine1,236,0,28,25,0,0.46171178799999996,56,52,keep
fine1,215,1,23,53,0,0.46171178799999996,52,50,keep
fine1,244,0,21,51,0,0.6925676820000001,50,44,keep
fine1,242,0,30,54,0,0.23085589399999998,44,40,keep
fine1,228,1,24,56,0,0.23085589399999998,40,35,keep
fine1,232,1,30,24,0,-0.46171178800000007,35,32,keep
fine0,6,0,6,6,1,0.665931414,32,26,keep
fine1,250,0,22,58,0,0.46171178799999996,26,24,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07mcbklxj`. Separate package, not an alias.
