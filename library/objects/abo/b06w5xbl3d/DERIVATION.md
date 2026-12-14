# ABO B06W5XBL3D: grey office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

58 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 10 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 58 (budget 64). Lost through-rays and signed premature hits: 92 → 35. Baseline covered scan area 1.4600974 of 1.4631983 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,0,47,47,1,-0.16497295499999998,92,92,no_gain
fine0,15,span,47,47,1,-0.10998196999999998,92,89,keep
fine0,18,span,48,49,1,0.05499098499999998,89,82,keep
fine0,15,span,46,46,1,-0.10998196999999998,82,76,keep
fine0,17,1,47,53,1,0.0,76,70,keep
fine0,23,span,50,50,1,-0.05499098499999999,70,67,keep
coarse1,19,span,10,10,2,0.29114486719999993,67,59,keep
fine0,19,span,49,55,1,0.10998196999999996,59,53,keep
fine1,14,span,53,57,0,-0.158876991,53,47,keep
coarse1,28,span,37,36,0,-0.14828519159999998,47,42,keep
fine1,126,span,5,5,2,0.4321681622499999,42,35,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
