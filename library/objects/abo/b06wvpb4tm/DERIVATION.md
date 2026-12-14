# ABO B06WVPB4TM: blue office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 100 → 70. Baseline covered scan area 1.3967628 of 1.3973955 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,27,27,0,-0.07683473979999997,100,100,no_gain
coarse1,31,span,27,27,0,-0.03841736989999997,100,100,no_gain
coarse1,32,span,27,27,0,0.0,100,100,no_gain
coarse1,34,span,27,27,0,0.07683473979999997,100,100,no_gain
fine1,142,0,27,27,0,-0.05488195699999998,100,100,no_gain
fine1,144,0,27,27,0,0.05488195699999997,100,100,no_gain
fine1,155,span,27,27,0,-0.10976391399999996,100,100,no_gain
coarse1,30,span,26,26,0,-0.07683473979999997,100,100,no_gain
coarse1,31,span,26,26,0,-0.03841736989999997,100,100,no_gain
coarse1,32,span,26,26,0,0.0,100,100,no_gain
coarse1,34,span,26,26,0,0.07683473979999997,100,100,no_gain
fine1,142,1,26,26,0,-0.05488195699999998,100,100,no_gain
fine1,144,1,26,26,0,0.05488195699999997,100,100,no_gain
fine1,155,span,26,26,0,-0.10976391399999996,100,100,no_gain
coarse1,28,span,38,38,0,-0.15366947959999994,100,95,keep
fine0,19,span,5,5,1,0.11038839199999995,95,89,keep
fine1,106,1,4,4,0,-0.10976391399999996,89,88,keep
fine0,15,span,17,15,1,-0.11038839199999997,88,85,keep
fine1,116,span,5,53,0,0.05488195699999997,85,82,keep
fine1,126,span,11,8,2,0.4296690922499999,82,79,keep
fine1,14,span,16,12,0,-0.16464587099999994,79,76,keep
fine1,231,span,19,14,2,0.7688815334999998,76,76,no_gain
fine1,231,span,1,1,2,0.7688815334999998,76,76,no_gain
fine1,45,0,34,28,2,0.15829913924999994,76,74,keep
fine0,20,0,14,10,1,0.16558258799999995,74,73,keep
fine0,14,0,19,13,1,-0.16558258799999995,73,72,keep
fine0,108,1,32,24,1,0.0,72,71,keep
fine0,142,0,49,49,1,-0.05519419599999999,71,70,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b06w5xbl3d`. Separate package, not an alias.
