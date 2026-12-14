# ABO B075Z8623J: dark brown office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 281 → 31. Baseline covered scan area 2.2511425 of 2.2517846 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,35,span,4,4,2,0.5496700807999999,281,270,keep
coarse1,42,span,5,49,0,-0.15066556259999994,270,270,no_gain
coarse1,43,span,5,49,0,-0.10044370839999997,270,231,keep
coarse1,42,span,5,50,2,0.7467216191999998,231,211,keep
fine0,198,1,6,53,1,-0.059392476,211,154,keep
fine0,119,1,4,48,1,-0.17817742799999997,154,152,keep
fine0,125,1,5,57,1,0.17817742799999997,152,145,keep
fine0,147,1,10,51,1,-0.17817742799999997,145,121,keep
fine0,169,1,7,52,1,-0.118784952,121,103,keep
fine1,170,1,42,34,2,0.6481958499999998,103,103,no_gain
fine1,176,1,42,34,2,0.6741236839999999,103,78,keep
fine1,170,0,41,33,2,0.6481958499999998,78,78,no_gain
fine1,177,0,41,33,2,0.6741236839999999,78,51,keep
fine0,126,1,5,58,1,-0.17817742799999997,51,,degenerate
fine0,127,1,5,58,1,-0.118784952,51,51,no_gain
fine0,128,1,5,58,1,-0.059392476,51,51,no_gain
fine0,129,1,5,58,1,0.0,51,51,no_gain
fine0,130,1,5,58,1,0.05939247599999998,51,51,no_gain
fine0,131,1,5,58,1,0.11878495199999996,51,51,no_gain
fine0,132,1,6,59,2,0.49262884599999984,51,49,keep
fine1,124,0,4,56,0,0.14349101199999992,49,49,no_gain
fine1,125,0,4,56,0,0.21523651799999993,49,45,keep
fine0,180,1,10,63,1,0.11878495199999996,45,40,keep
fine1,124,0,4,70,0,0.14349101199999992,40,40,no_gain
fine0,77,0,36,25,1,-0.17817742799999997,40,35,keep
fine1,176,span,11,73,0,-0.14349101199999997,35,35,no_gain
fine1,176,span,9,62,0,-0.14349101199999997,35,35,no_gain
fine1,12,0,42,30,0,0.14349101199999992,35,35,no_gain
fine1,60,0,58,44,2,0.23335050599999993,35,33,keep
fine1,124,1,7,68,0,0.14349101199999992,33,31,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
