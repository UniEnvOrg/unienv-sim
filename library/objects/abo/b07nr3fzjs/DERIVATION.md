# ABO B07NR3FZJS: black and red gaming chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 127 → 42. Baseline covered scan area 3.2505157 of 3.4749824 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,5,5,2,0.7029026207999999,127,119,keep
coarse1,42,span,6,49,2,0.9548865791999998,119,107,keep
fine0,148,1,6,50,1,-0.13898877599999998,107,72,keep
fine0,197,1,8,51,1,-0.13898877599999998,72,53,keep
fine0,17,0,23,19,2,0.09946735199999998,53,46,keep
fine0,237,span,1,1,2,1.1272966559999997,46,46,no_gain
fine1,224,1,1,1,2,1.0941408719999997,46,46,no_gain
fine1,238,span,1,1,2,1.1604524399999998,46,46,no_gain
fine0,14,span,19,15,1,-0.20848316399999994,46,42,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hj66bll`. Separate package, not an alias.
