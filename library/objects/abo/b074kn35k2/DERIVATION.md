# ABO B074KN35K2: brown drawer cabinet

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

43 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 43 → 43 (budget 64). Lost through-rays and signed premature hits: 47 → 47. Baseline covered scan area 4.6527672 of 4.8174567 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,169,0,0,0,0,-0.121460562,47,47,no_gain
fine1,173,0,0,0,0,0.12146056199999997,47,47,no_gain
fine1,254,0,0,0,0,-0.060730281,47,47,no_gain
fine1,255,0,0,0,0,0.0,47,47,no_gain
fine1,64,0,2,2,2,0.17370082499999998,47,47,no_gain
fine1,71,0,2,2,2,0.19107090749999997,47,47,no_gain
fine1,78,0,2,2,2,0.20844099,47,47,no_gain
fine1,85,0,2,2,2,0.22581107250000002,47,47,no_gain
fine1,92,0,2,2,2,0.24318115499999998,47,47,no_gain
fine1,99,0,2,2,2,0.2605512375,47,47,no_gain
fine1,106,0,2,2,2,0.27792131999999997,47,47,no_gain
fine1,113,0,2,2,2,0.2952914025,47,47,no_gain
fine1,120,0,2,2,2,0.312661485,47,47,no_gain
fine1,127,0,2,2,2,0.3300315675,47,47,no_gain
fine1,134,0,2,2,2,0.34740165,47,47,no_gain
fine1,150,0,2,2,2,0.38214181499999994,47,47,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
