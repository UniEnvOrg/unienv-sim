# ABO B07MCBKLXJ: silver metal bed

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

57 bounded convex pieces. Connected components subdivided by 23 axis-aligned cuts chosen to reduce excess hull volume; then 9 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 57 (budget 64). Lost through-rays and signed premature hits: 68 → 23. Baseline covered scan area 24.4148831 of 24.4298109 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,238,0,18,18,0,-0.58078791,68,64,keep
fine1,239,1,19,49,0,-0.38719194,64,60,keep
fine1,205,1,21,19,0,-0.19359597,60,44,keep
fine1,249,0,20,51,0,0.19359596999999995,44,44,no_gain
fine1,250,0,20,51,0,0.3871919399999999,44,42,keep
fine1,230,0,25,21,0,0.58078791,42,42,no_gain
fine1,236,0,25,21,0,0.3871919399999999,42,36,keep
fine1,224,1,24,20,0,-0.58078791,36,36,no_gain
fine1,232,1,24,20,0,-0.38719194,36,31,keep
fine1,268,0,20,54,0,-0.19359597,31,29,keep
fine1,222,1,24,53,0,0.3871919399999999,29,27,keep
fine1,247,0,27,59,0,-0.19359597,27,23,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
