# ABO B082SVGL8Y: cream wingback chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 250 → 11. Baseline covered scan area 5.2359714 of 5.2360404 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,45,span,9,9,0,0.0,250,174,keep
fine0,161,1,9,48,1,-0.2513312909999999,174,78,keep
fine0,126,1,11,49,1,-0.2513312909999999,78,48,keep
fine0,188,1,10,51,1,0.2513312909999999,48,33,keep
fine1,164,span,0,0,0,0.0,33,25,keep
fine0,42,1,26,21,1,-0.2513312909999999,25,25,no_gain
fine0,43,1,26,21,1,-0.16755419399999996,25,25,no_gain
fine0,47,1,26,21,1,0.1675541939999999,25,25,no_gain
fine0,48,1,26,21,1,0.2513312909999999,25,25,no_gain
fine1,47,span,26,21,0,0.1931673819999999,25,25,no_gain
fine1,48,span,26,21,0,0.2897510729999999,25,25,no_gain
fine1,164,span,49,44,0,0.0,25,23,keep
fine1,164,span,52,46,2,0.6239735099999998,23,17,keep
fine0,126,1,9,8,1,-0.2513312909999999,17,11,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b082svplzy`. Separate package, not an alias.
