# ABO B07K8XX4GJ: black and white folding bed

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 373 → 28. Baseline covered scan area 6.2377001 of 6.5302026 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,27,span,0,0,0,-0.32271435000000004,373,209,keep
coarse1,35,span,1,49,0,0.19362861000000003,209,179,keep
coarse1,36,span,49,47,0,0.25817148000000006,179,118,keep
fine1,35,0,7,5,0,-0.2766123,118,,degenerate
fine1,36,0,7,5,0,-0.18440820000000002,118,,degenerate
fine1,37,0,7,5,0,-0.09220410000000001,118,82,keep
coarse1,27,span,49,46,0,-0.32271435000000004,82,38,keep
fine1,61,0,8,55,0,0.18440819999999997,38,,degenerate
fine1,62,1,8,55,0,0.2766123,38,,degenerate
fine1,67,0,8,55,0,0.09220409999999998,38,28,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
