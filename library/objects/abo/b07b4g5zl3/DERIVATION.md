# ABO B07B4G5ZL3: grey upholstered ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

42 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 36 → 42 (budget 64). Lost through-rays and signed premature hits: 39 → 14. Baseline covered scan area 3.7642774 of 3.7642774 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,57,span,7,7,1,-0.174147368,39,33,keep
fine0,59,span,8,37,1,0.0,33,27,keep
fine0,61,span,9,39,1,0.17414736799999994,27,24,keep
fine0,62,span,10,41,2,0.13763697975,24,21,keep
fine1,56,span,10,42,0,-0.242362833,21,21,no_gain
fine1,57,span,10,42,0,-0.16157522200000002,21,21,no_gain
fine1,58,span,10,42,0,-0.08078761100000001,21,21,no_gain
fine1,59,span,10,42,0,0.0,21,21,no_gain
fine1,60,span,10,42,0,0.08078761099999998,21,21,no_gain
fine1,61,span,10,42,0,0.16157522199999996,21,21,no_gain
fine1,62,span,10,42,0,0.242362833,21,21,no_gain
fine1,56,span,7,36,0,-0.242362833,21,15,keep
fine1,62,span,8,45,0,0.242362833,15,14,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4db68p`. Separate package, not an alias.
