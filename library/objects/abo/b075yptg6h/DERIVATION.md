# ABO B075YPTG6H: mustard dining chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 400 → 23. Baseline covered scan area 1.0584386 of 1.0584386 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,7,span,9,9,0,0.034748102899999966,400,333,keep
coarse1,8,span,11,10,0,0.06949620579999996,333,249,keep
fine1,0,0,9,48,2,0.021230964249999998,249,148,keep
fine1,0,1,12,50,2,0.021230964249999998,148,97,keep
fine1,4,0,11,49,2,0.021230964249999998,97,45,keep
fine1,5,1,15,51,2,0.021230964249999998,45,23,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075yn3hpq`. Separate package, not an alias.
