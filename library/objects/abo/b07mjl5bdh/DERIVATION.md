# ABO B07MJL5BDH: tan bed with upholstered headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 86 → 73. Baseline covered scan area 40.1562679 of 40.1869360 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,0,span,11,11,0,-0.53385873,86,86,no_gain
fine1,1,span,11,11,0,-0.35590582000000004,86,86,no_gain
fine1,2,span,11,11,0,-0.17795291000000002,86,86,no_gain
fine1,3,span,11,11,0,0.0,86,86,no_gain
fine1,4,span,11,11,0,0.17795290999999996,86,86,no_gain
fine1,5,span,11,11,0,0.35590581999999993,86,86,no_gain
fine1,6,span,11,11,0,0.53385873,86,86,no_gain
fine1,0,span,10,10,0,-0.53385873,86,86,no_gain
fine1,1,span,10,10,0,-0.35590582000000004,86,86,no_gain
fine1,2,span,10,10,0,-0.17795291000000002,86,86,no_gain
fine1,3,span,10,10,0,0.0,86,86,no_gain
fine1,4,span,10,10,0,0.17795290999999996,86,86,no_gain
fine1,5,span,10,10,0,0.35590581999999993,86,86,no_gain
fine1,6,span,10,10,0,0.53385873,86,86,no_gain
fine1,224,span,14,14,0,-0.53385873,86,85,keep
fine1,224,span,30,29,0,-0.53385873,85,81,keep
fine1,224,span,9,9,0,-0.53385873,81,76,keep
fine1,230,span,16,49,0,0.53385873,76,76,no_gain
fine1,239,span,16,49,0,-0.35590582000000004,76,76,no_gain
fine1,243,0,16,49,0,0.35590581999999993,76,77,no_gain
fine1,230,span,10,53,0,0.53385873,76,76,no_gain
fine1,239,span,10,53,0,-0.35590582000000004,76,76,no_gain
fine1,230,span,32,51,0,0.53385873,76,78,no_gain
fine1,239,span,32,51,0,-0.35590582000000004,76,76,no_gain
fine1,250,span,32,51,0,0.35590581999999993,76,76,no_gain
fine0,21,span,1,1,1,-0.666676998,76,73,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07mccrp2g`. Separate package, not an alias.
