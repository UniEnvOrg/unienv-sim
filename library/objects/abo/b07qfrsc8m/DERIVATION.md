# ABO B07QFRSC8M: navy dining chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 42 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 111 → 108. Baseline covered scan area 1.5694301 of 1.5694301 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,6,span,22,22,0,2.7755575615628914e-17,111,111,no_gain
coarse1,7,span,22,22,0,0.036553995099999986,111,111,no_gain
coarse1,8,span,22,22,0,0.0731079902,111,111,no_gain
coarse1,9,span,22,22,0,0.10966198530000001,111,111,no_gain
coarse1,10,span,22,22,0,0.14621598039999997,111,111,no_gain
coarse1,11,span,22,22,0,0.1827699755,111,111,no_gain
coarse1,12,span,22,22,0,0.21932397059999995,111,111,no_gain
fine1,8,span,22,22,0,-0.10443998599999998,111,111,no_gain
fine1,9,span,22,22,0,-0.05221999299999999,111,111,no_gain
fine1,10,span,22,22,0,0.0,111,111,no_gain
fine1,11,span,22,22,0,0.05221999299999998,111,111,no_gain
fine1,12,span,22,22,0,0.10443998599999996,111,111,no_gain
fine1,13,span,22,22,0,0.15665997899999995,111,111,no_gain
coarse1,6,span,20,20,0,2.7755575615628914e-17,111,111,no_gain
coarse1,7,span,20,20,0,0.036553995099999986,111,111,no_gain
coarse1,8,span,20,20,0,0.0731079902,111,111,no_gain
coarse1,9,span,20,20,0,0.10966198530000001,111,111,no_gain
coarse1,10,span,20,20,0,0.14621598039999997,111,111,no_gain
coarse1,11,span,20,20,0,0.1827699755,111,111,no_gain
coarse1,12,span,20,20,0,0.21932397059999995,111,111,no_gain
fine1,8,span,20,20,0,-0.10443998599999998,111,111,no_gain
fine1,9,span,20,20,0,-0.05221999299999999,111,111,no_gain
fine1,10,span,20,20,0,0.0,111,111,no_gain
fine1,11,span,20,20,0,0.05221999299999998,111,111,no_gain
fine1,12,span,20,20,0,0.10443998599999996,111,111,no_gain
fine1,13,span,20,20,0,0.15665997899999995,111,111,no_gain
fine0,148,1,9,9,2,0.47446181749999977,111,111,no_gain
fine0,155,1,9,9,2,0.4960282637499998,111,112,no_gain
fine0,162,1,9,9,2,0.5175947099999998,111,113,no_gain
fine1,91,span,2,2,0,-0.15665997899999995,111,108,keep
coarse1,0,span,22,21,2,0.11214552049999997,108,108,no_gain
coarse1,0,span,24,23,2,0.11214552049999997,108,108,no_gain
coarse1,26,span,12,11,2,0.45720866049999986,108,108,no_gain
coarse1,26,span,16,15,2,0.45720866049999986,108,108,no_gain
coarse1,26,span,20,19,2,0.45720866049999986,108,108,no_gain
coarse1,26,span,26,25,2,0.45720866049999986,108,108,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
