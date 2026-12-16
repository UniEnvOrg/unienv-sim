# ABO B07MJL66D4: white and brown bed with upholstered headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 19 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 84 → 66. Baseline covered scan area 40.1336833 of 40.2082016 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,0,span,11,11,0,-0.53385873,84,84,no_gain
fine1,1,span,11,11,0,-0.35590582000000004,84,84,no_gain
fine1,2,span,11,11,0,-0.17795291000000002,84,84,no_gain
fine1,3,span,11,11,0,0.0,84,84,no_gain
fine1,4,span,11,11,0,0.17795290999999996,84,84,no_gain
fine1,5,span,11,11,0,0.35590581999999993,84,84,no_gain
fine1,6,span,11,11,0,0.53385873,84,84,no_gain
fine1,0,span,10,10,0,-0.53385873,84,84,no_gain
fine1,1,span,10,10,0,-0.35590582000000004,84,84,no_gain
fine1,2,span,10,10,0,-0.17795291000000002,84,84,no_gain
fine1,3,span,10,10,0,0.0,84,84,no_gain
fine1,4,span,10,10,0,0.17795290999999996,84,84,no_gain
fine1,5,span,10,10,0,0.35590581999999993,84,84,no_gain
fine1,6,span,10,10,0,0.53385873,84,84,no_gain
fine1,0,span,12,12,0,-0.53385873,84,84,no_gain
fine1,1,span,12,12,0,-0.35590582000000004,84,84,no_gain
fine1,2,span,12,12,0,-0.17795291000000002,84,84,no_gain
fine1,3,span,12,12,0,0.0,84,84,no_gain
fine1,4,span,12,12,0,0.17795290999999996,84,84,no_gain
fine1,5,span,12,12,0,0.35590581999999993,84,84,no_gain
fine1,6,span,12,12,0,0.53385873,84,84,no_gain
fine1,230,span,30,30,0,0.53385873,84,83,keep
fine1,231,span,30,48,0,-0.53385873,83,79,keep
fine1,230,span,8,8,0,0.53385873,79,75,keep
fine1,231,span,8,52,0,-0.53385873,75,72,keep
fine1,253,span,33,51,0,-0.35590582000000004,72,72,no_gain
fine1,257,span,33,51,0,0.35590581999999993,72,69,keep
fine0,21,span,0,0,1,-0.666676998,69,66,keep
fine1,253,span,10,55,0,-0.35590582000000004,66,66,no_gain
fine1,253,span,34,56,0,-0.35590582000000004,66,66,no_gain
```

Listing size disregarded: 0.07874 × 1.4122 × 1.364 m vs scan 1.7795 × 2.2223 × 1.6327 m (category-size check).

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07mm5dhsc`. Separate package, not an alias.
