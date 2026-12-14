# ABO B075YQXR5P: black dining chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 12 → 14 (budget 64). Lost through-rays and signed premature hits: 28 → 17. Baseline covered scan area 1.3029261 of 1.3029261 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,147,1,9,9,1,-0.16275526199999998,28,34,no_gain
fine0,148,1,9,9,1,-0.108503508,28,33,no_gain
fine0,156,1,9,9,1,-0.054251754,28,32,no_gain
fine1,141,0,9,9,2,0.42051095099999986,28,33,no_gain
fine1,148,0,9,9,2,0.44053528199999986,28,24,keep
coarse1,42,span,10,13,2,0.5767007327999999,24,17,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
