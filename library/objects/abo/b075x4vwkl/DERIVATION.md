# ABO B075X4VWKL: charcoal accent chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

25 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 21 → 25 (budget 64). Lost through-rays and signed premature hits: 138 → 86. Baseline covered scan area 5.3692484 of 5.3692484 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,15,span,3,3,0,-0.2643000247999999,138,136,keep
coarse1,15,span,2,2,0,-0.2643000247999999,136,88,keep
coarse1,35,span,3,24,0,0.19822501859999997,88,88,no_gain
coarse1,36,span,3,24,0,0.26430002480000003,88,88,no_gain
coarse1,37,span,3,24,0,0.330375031,88,88,no_gain
coarse1,43,span,3,24,0,-0.13215001239999996,88,88,no_gain
coarse1,44,span,3,24,0,-0.06607500619999995,88,88,no_gain
fine1,146,span,3,24,0,0.28317859799999995,88,88,no_gain
fine1,151,span,3,24,0,0.09439286599999996,88,88,no_gain
fine1,152,span,3,24,0,0.18878573199999993,88,88,no_gain
fine1,157,span,3,24,0,0.0,88,88,no_gain
fine1,163,span,3,24,0,-0.09439286599999999,88,88,no_gain
fine1,197,span,3,24,0,-0.18878573199999998,88,88,no_gain
coarse1,35,span,5,22,0,0.19822501859999997,88,88,no_gain
coarse1,36,span,5,22,0,0.26430002480000003,88,88,no_gain
coarse1,37,span,5,22,0,0.330375031,88,88,no_gain
coarse1,43,span,5,22,0,-0.13215001239999996,88,88,no_gain
coarse1,44,span,5,22,0,-0.06607500619999995,88,88,no_gain
fine1,146,span,5,22,0,0.28317859799999995,88,88,no_gain
fine1,151,span,5,22,0,0.09439286599999996,88,88,no_gain
fine1,152,span,5,22,0,0.18878573199999993,88,88,no_gain
fine1,157,span,5,22,0,0.0,88,88,no_gain
fine1,163,span,5,22,0,-0.09439286599999999,88,88,no_gain
fine1,197,span,5,22,0,-0.18878573199999998,88,88,no_gain
fine1,126,1,2,23,2,0.4806737087499999,88,87,keep
fine1,126,0,5,21,2,0.4806737087499999,87,86,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075x33rzt`. Separate package, not an alias.
