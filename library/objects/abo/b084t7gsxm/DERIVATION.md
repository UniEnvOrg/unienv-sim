# ABO B084T7GSXM: brown office chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 281 → 25. Baseline covered scan area 1.3360374 of 1.3372145 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,31,span,11,11,2,0.46521390240000005,281,147,keep
coarse0,31,span,10,10,1,-0.04049349149999998,147,91,keep
coarse1,27,span,10,50,0,-0.2099680765,91,72,keep
coarse1,37,span,11,53,0,0.20996807650000004,72,61,keep
fine0,130,span,14,48,1,0.05784784499999999,61,38,keep
fine0,142,0,10,52,2,0.46082509199999994,38,37,keep
fine0,142,0,13,55,2,0.46082509199999994,37,32,keep
fine1,168,0,15,51,0,-0.179972637,32,25,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
