# ABO B074KMW499: brown media cabinet

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 10 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 30 → 30 (budget 64). Lost through-rays and signed premature hits: 222 → 222. Baseline covered scan area 7.7782019 of 7.7782019 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,1,span,4,4,1,-0.13373081050000002,222,222,no_gain
coarse0,2,span,4,4,1,-0.10698464840000002,222,222,no_gain
coarse0,3,span,4,4,1,-0.08023848630000001,222,222,no_gain
coarse0,4,span,4,4,1,-0.05349232420000001,222,222,no_gain
coarse0,5,span,4,4,1,-0.0267461621,222,222,no_gain
coarse0,6,span,4,4,1,0.0,222,222,no_gain
coarse0,7,span,4,4,1,0.0267461621,222,222,no_gain
coarse0,8,span,4,4,1,0.0534923242,222,222,no_gain
coarse0,9,span,4,4,1,0.0802384863,222,222,no_gain
coarse0,10,span,4,4,1,0.10698464840000002,222,222,no_gain
coarse0,11,span,4,4,1,0.1337308105,222,222,no_gain
coarse0,12,span,4,4,1,0.16047697260000002,222,222,no_gain
coarse1,0,span,4,4,0,-0.6472021835999999,222,222,no_gain
coarse1,1,span,4,4,0,-0.5393351529999999,222,222,no_gain
coarse1,2,span,4,4,0,-0.4314681224,222,222,no_gain
coarse1,3,span,4,4,0,-0.32360109179999996,222,222,no_gain
coarse1,4,span,4,4,0,-0.2157340612,222,222,no_gain
coarse1,5,span,4,4,0,-0.10786703060000002,222,222,no_gain
coarse1,7,span,4,4,0,0.10786703059999991,222,222,no_gain
coarse1,8,span,4,4,0,0.21573406119999994,222,222,no_gain
coarse1,9,span,4,4,0,0.32360109179999996,222,222,no_gain
coarse1,10,span,4,4,0,0.4314681223999999,222,222,no_gain
coarse1,11,span,4,4,0,0.5393351529999999,222,222,no_gain
coarse1,12,span,4,4,0,0.6472021835999999,222,222,no_gain
fine0,7,span,4,4,1,-0.114626409,222,222,no_gain
fine0,8,span,4,4,1,-0.07641760600000001,222,222,no_gain
fine0,9,span,4,4,1,-0.038208803000000006,222,222,no_gain
fine0,11,span,4,4,1,0.03820880299999999,222,222,no_gain
fine0,12,span,4,4,1,0.07641760599999999,222,222,no_gain
fine0,13,span,4,4,1,0.114626409,222,222,no_gain
fine1,7,span,4,4,0,-0.46228727399999997,222,222,no_gain
fine1,8,span,4,4,0,-0.308191516,222,222,no_gain
fine1,9,span,4,4,0,-0.154095758,222,222,no_gain
fine1,11,span,4,4,0,0.15409575799999997,222,222,no_gain
fine1,12,span,4,4,0,0.30819151599999994,222,222,no_gain
fine1,13,span,4,4,0,0.46228727399999997,222,222,no_gain
fine1,185,1,12,12,0,0.0,222,222,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
