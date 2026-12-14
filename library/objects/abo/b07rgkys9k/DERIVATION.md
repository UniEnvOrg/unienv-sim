# ABO B07RGKYS9K: black office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 138 → 50. Baseline covered scan area 2.0829959 of 2.1700926 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,183,0,17,17,2,0.6716259449999998,138,110,keep
fine0,14,span,47,46,1,-0.19617429899999997,110,104,keep
fine0,15,1,48,51,1,-0.13078286599999997,104,97,keep
coarse1,4,span,3,3,0,-0.0867700162,97,92,keep
fine0,16,span,3,54,1,-0.06539143299999998,92,89,keep
fine0,144,0,6,4,2,0.5223757349999998,89,87,keep
fine0,142,0,0,0,2,0.5223757349999998,87,87,no_gain
fine0,155,0,0,0,2,0.5721258049999999,87,87,no_gain
fine0,162,0,0,0,2,0.5970008399999999,87,87,no_gain
fine0,169,0,0,0,2,0.6218758749999999,87,86,keep
fine0,16,span,53,53,1,-0.06539143299999998,86,80,keep
fine0,158,0,8,59,2,0.5721258049999999,80,78,keep
fine0,165,0,9,65,2,0.5970008399999999,78,77,keep
fine0,173,0,10,67,2,0.6218758749999999,77,75,keep
fine0,31,1,57,63,1,0.0,75,76,no_gain
fine1,19,span,57,63,0,0.12395716599999995,75,68,keep
fine0,17,0,5,57,1,0.0,68,61,keep
fine0,105,0,3,2,1,-0.19617429899999997,61,61,no_gain
fine0,106,0,3,2,1,-0.13078286599999997,61,61,no_gain
fine0,110,0,3,2,1,0.13078286599999994,61,61,no_gain
fine0,111,0,3,2,1,0.19617429899999997,61,61,no_gain
fine1,108,0,3,2,0,0.0,61,55,keep
fine0,177,0,1,61,1,-0.06539143299999998,55,55,no_gain
fine0,183,0,1,61,1,-0.13078286599999997,55,54,keep
fine0,179,0,14,69,1,0.06539143299999997,54,54,no_gain
fine0,187,0,14,69,1,0.13078286599999994,54,55,no_gain
fine1,189,span,14,69,2,0.6965009799999998,54,54,no_gain
coarse1,31,span,18,8,2,0.5273507419999999,54,54,no_gain
fine1,158,span,18,8,2,0.5721258049999999,54,54,no_gain
fine1,165,span,18,8,2,0.5970008399999999,54,54,no_gain
coarse1,31,span,17,7,2,0.5273507419999999,54,54,no_gain
fine1,158,span,17,7,2,0.5721258049999999,54,54,no_gain
fine1,165,span,17,7,2,0.5970008399999999,54,54,no_gain
fine0,19,1,62,47,1,0.13078286599999994,54,50,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
