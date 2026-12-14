# ABO B082DMQ8L4: grey office chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

63 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 15 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 63 (budget 64). Lost through-rays and signed premature hits: 124 → 77. Baseline covered scan area 2.2010319 of 2.2074638 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,28,span,2,2,1,-0.2073631756,124,124,no_gain
coarse0,29,span,2,2,1,-0.15552238170000002,124,124,no_gain
coarse0,30,span,2,2,1,-0.1036815878,124,124,no_gain
coarse0,31,span,2,2,1,-0.051840793900000015,124,124,no_gain
coarse0,32,span,2,2,1,0.0,124,124,no_gain
fine0,133,span,2,2,1,-0.22217483100000002,124,124,no_gain
fine0,134,span,2,2,1,-0.148116554,124,124,no_gain
fine0,135,span,2,2,1,-0.074058277,124,124,no_gain
fine0,151,span,2,2,1,0.07405827699999999,124,124,no_gain
coarse0,28,span,3,3,1,-0.2073631756,124,124,no_gain
coarse0,29,span,3,3,1,-0.15552238170000002,124,124,no_gain
coarse0,30,span,3,3,1,-0.1036815878,124,124,no_gain
coarse0,31,span,3,3,1,-0.051840793900000015,124,124,no_gain
coarse0,32,span,3,3,1,0.0,124,124,no_gain
fine0,133,span,3,3,1,-0.22217483100000002,124,124,no_gain
fine0,134,span,3,3,1,-0.148116554,124,124,no_gain
fine0,135,span,3,3,1,-0.074058277,124,124,no_gain
fine0,151,span,3,3,1,0.07405827699999999,124,124,no_gain
coarse0,6,span,9,9,1,0.0,124,121,keep
coarse1,7,span,11,10,0,0.044777689600000004,121,118,keep
coarse1,5,span,10,49,0,-0.044777689600000004,118,117,keep
fine0,21,span,14,11,1,-0.22217483100000002,117,113,keep
fine0,26,span,10,52,1,0.14811655399999998,113,109,keep
fine0,26,span,14,51,1,0.14811655399999998,109,102,keep
fine0,30,span,8,8,2,0.12858834875,102,99,keep
fine0,30,span,7,7,2,0.12858834875,99,93,keep
fine1,77,0,37,29,0,-0.191904384,93,91,keep
fine0,29,0,19,55,1,-0.148116554,91,89,keep
fine0,98,span,22,13,1,-0.22217483100000002,89,86,keep
fine1,85,0,40,65,0,-0.127936256,86,83,keep
fine0,45,0,15,50,1,0.0,83,81,keep
fine0,44,0,21,67,1,-0.074058277,81,79,keep
coarse0,18,span,27,15,1,-0.051840793900000015,79,77,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
