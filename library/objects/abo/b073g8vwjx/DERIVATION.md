# ABO B073G8VWJX: red upholstered ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 8 → 12 (budget 64). Lost through-rays and signed premature hits: 56 → 32. Baseline covered scan area 3.6226498 of 3.6226498 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,2,span,0,0,1,-0.13920322359999998,56,48,keep
coarse0,10,span,1,9,1,0.1392032236,48,47,keep
coarse1,1,span,0,8,0,-0.3318776965,47,47,no_gain
coarse1,2,span,0,8,0,-0.26550215720000003,47,47,no_gain
coarse1,3,span,0,8,0,-0.19912661790000002,47,47,no_gain
coarse1,4,span,0,8,0,-0.13275107860000002,47,47,no_gain
coarse1,5,span,0,8,0,-0.06637553930000001,47,47,no_gain
coarse1,6,span,0,8,0,-5.551115123125783e-17,47,47,no_gain
coarse1,7,span,0,8,0,0.06637553929999995,47,47,no_gain
coarse1,8,span,0,8,0,0.13275107859999996,47,47,no_gain
coarse1,9,span,0,8,0,0.1991266178999999,47,47,no_gain
coarse1,10,span,0,8,0,0.2655021572,47,47,no_gain
coarse1,11,span,0,8,0,0.33187769649999993,47,47,no_gain
fine1,35,span,0,8,0,-0.284466597,47,47,no_gain
fine1,36,span,0,8,0,-0.189644398,47,47,no_gain
fine1,37,span,0,8,0,-0.094822199,47,47,no_gain
fine1,38,span,0,8,0,0.0,47,47,no_gain
fine1,39,span,0,8,0,0.09482219899999997,47,47,no_gain
fine1,40,span,0,8,0,0.18964439799999994,47,47,no_gain
fine1,41,span,0,8,0,0.284466597,47,47,no_gain
coarse1,1,span,2,11,0,-0.3318776965,47,47,no_gain
coarse1,2,span,2,11,0,-0.26550215720000003,47,47,no_gain
coarse1,3,span,2,11,0,-0.19912661790000002,47,47,no_gain
coarse1,4,span,2,11,0,-0.13275107860000002,47,47,no_gain
coarse1,5,span,2,11,0,-0.06637553930000001,47,47,no_gain
coarse1,6,span,2,11,0,-5.551115123125783e-17,47,47,no_gain
coarse1,7,span,2,11,0,0.06637553929999995,47,47,no_gain
coarse1,8,span,2,11,0,0.13275107859999996,47,47,no_gain
coarse1,9,span,2,11,0,0.1991266178999999,47,47,no_gain
coarse1,10,span,2,11,0,0.2655021572,47,47,no_gain
coarse1,11,span,2,11,0,0.33187769649999993,47,47,no_gain
fine1,35,span,2,11,0,-0.284466597,47,47,no_gain
fine1,36,span,2,11,0,-0.189644398,47,47,no_gain
fine1,37,span,2,11,0,-0.094822199,47,47,no_gain
fine1,38,span,2,11,0,0.0,47,47,no_gain
fine1,39,span,2,11,0,0.09482219899999997,47,47,no_gain
fine1,40,span,2,11,0,0.18964439799999994,47,47,no_gain
fine1,41,span,2,11,0,0.284466597,47,47,no_gain
fine0,36,span,1,10,1,-0.099430874,47,44,keep
fine0,37,span,2,13,2,0.0680900835,44,32,keep
fine1,35,span,1,12,0,-0.284466597,32,32,no_gain
fine1,36,span,1,12,0,-0.189644398,32,32,no_gain
fine1,37,span,1,12,0,-0.094822199,32,32,no_gain
fine1,38,span,1,12,0,0.0,32,32,no_gain
fine1,39,span,1,12,0,0.09482219899999997,32,32,no_gain
fine1,40,span,1,12,0,0.18964439799999994,32,32,no_gain
fine1,41,span,1,12,0,0.284466597,32,32,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
