# ABO B07HZ4NFSL: navy upholstered sofa

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 56 → 16. Baseline covered scan area 12.2420352 of 12.2420352 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,186,1,7,7,0,0.09869012299999995,56,56,no_gain
fine1,187,1,7,7,0,0.1973802459999999,56,56,no_gain
fine1,191,1,7,7,0,-0.09869012299999998,56,56,no_gain
fine1,192,1,7,7,0,0.0,56,56,no_gain
fine1,195,1,7,7,0,0.2960703689999999,56,56,no_gain
fine1,218,1,7,7,0,-0.19738024599999995,56,55,keep
fine1,186,0,9,8,0,0.09869012299999995,55,55,no_gain
fine1,187,0,9,8,0,0.1973802459999999,55,55,no_gain
fine1,191,0,9,8,0,-0.09869012299999998,55,54,keep
fine1,191,0,2,2,0,-0.09869012299999998,54,43,keep
fine1,192,0,4,3,0,0.0,43,16,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hz48zv7`. Separate package, not an alias.
