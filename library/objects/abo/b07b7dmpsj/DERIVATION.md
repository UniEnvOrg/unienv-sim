# ABO B07B7DMPSJ: brown office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 74 → 51. Baseline covered scan area 2.6095600 of 2.6279721 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,213,span,0,0,0,0.0,74,65,keep
fine1,226,span,0,48,0,-0.07881397899999998,65,60,keep
fine1,213,span,9,7,0,0.0,60,57,keep
fine1,158,span,12,9,2,0.5047730017499998,57,57,no_gain
fine1,165,span,12,9,2,0.5267196539999999,57,57,no_gain
fine1,172,span,12,9,2,0.5486663062499999,57,57,no_gain
fine1,179,span,12,9,2,0.5706129584999999,57,57,no_gain
fine1,186,span,12,9,2,0.5925596107499999,57,57,no_gain
fine1,158,span,11,8,2,0.5047730017499998,57,57,no_gain
fine1,165,span,11,8,2,0.5267196539999999,57,57,no_gain
fine1,172,span,11,8,2,0.5486663062499999,57,57,no_gain
fine1,179,span,11,8,2,0.5706129584999999,57,57,no_gain
fine1,186,span,11,8,2,0.5925596107499999,57,57,no_gain
fine1,226,span,9,52,0,-0.07881397899999998,57,51,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b7dkrvm`. Separate package, not an alias.
