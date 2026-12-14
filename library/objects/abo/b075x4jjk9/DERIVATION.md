# ABO B075X4JJK9: red accent chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

28 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 22 → 28 (budget 64). Lost through-rays and signed premature hits: 139 → 29. Baseline covered scan area 5.5111620 of 5.5111620 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,15,span,4,4,0,-0.2757835919999999,139,136,keep
coarse1,15,span,6,5,0,-0.2757835919999999,136,91,keep
coarse1,34,span,7,25,0,0.137891796,91,89,keep
coarse1,34,span,5,23,0,0.137891796,89,44,keep
coarse1,43,span,5,28,2,0.7319262599999998,44,43,keep
coarse1,43,span,9,26,2,0.7319262599999998,43,29,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075x33rzt`. Separate package, not an alias.
