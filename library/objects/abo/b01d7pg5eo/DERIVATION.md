# ABO B01D7PG5EO: brown office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 102 → 50. Baseline covered scan area 4.0250955 of 4.0301879 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,27,span,6,6,2,0.6720796174999999,102,100,keep
coarse0,37,span,8,7,2,0.6720796174999999,100,98,keep
fine1,123,span,6,48,0,0.08316158999999995,98,98,no_gain
fine1,128,span,6,48,0,-0.08316158999999998,98,98,no_gain
fine1,129,span,6,48,0,0.0,98,98,no_gain
fine1,131,span,6,48,0,0.1663231799999999,98,98,no_gain
fine1,123,span,8,50,0,0.08316158999999995,98,98,no_gain
fine1,128,span,8,50,0,-0.08316158999999998,98,98,no_gain
fine1,129,span,8,50,0,0.0,98,98,no_gain
fine1,131,span,8,50,0,0.1663231799999999,98,98,no_gain
coarse0,27,span,7,49,1,-0.2870504629999999,98,97,keep
coarse0,37,span,10,51,1,0.2870504629999999,97,88,keep
fine0,18,1,1,1,1,0.08201441799999996,88,77,keep
fine1,150,span,8,52,0,0.0,77,77,no_gain
fine1,151,span,8,52,0,0.08316158999999995,77,77,no_gain
fine1,156,span,8,52,0,-0.08316158999999998,77,77,no_gain
fine1,150,span,12,55,0,0.0,77,77,no_gain
fine1,151,span,12,55,0,0.08316158999999995,77,77,no_gain
fine1,156,span,12,55,0,-0.08316158999999998,77,77,no_gain
fine0,86,0,6,5,1,-0.08201441799999998,77,75,keep
fine0,16,0,4,3,1,-0.08201441799999998,75,73,keep
coarse0,15,span,30,23,1,-0.2296403703999999,73,70,keep
fine0,88,0,8,59,1,0.08201441799999996,70,68,keep
fine0,95,1,16,8,1,0.08201441799999996,68,68,no_gain
fine1,104,span,16,8,0,0.2494847699999999,68,65,keep
fine0,17,0,5,61,1,0.0,65,61,keep
fine0,7,span,30,20,1,-0.24604325399999993,61,58,keep
fine0,13,span,27,17,1,0.24604325399999993,58,55,keep
fine0,128,1,0,0,1,-0.08201441799999998,55,54,keep
fine0,85,0,37,63,1,-0.16402883599999996,54,52,keep
fine0,129,1,1,75,1,0.0,52,50,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
