# ABO B07B51FDV8: brown floor lamp

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 27 → 19. Baseline covered scan area 1.6021715 of 1.6065514 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,32,span,13,13,2,0.8003935662,27,27,no_gain
fine0,136,span,13,13,2,0.75508827,27,27,no_gain
fine0,143,span,13,13,2,0.7928426834999999,27,27,no_gain
fine0,150,span,13,13,2,0.830597097,27,27,no_gain
fine0,157,span,13,13,2,0.8683515104999999,27,27,no_gain
fine0,164,span,13,13,2,0.906105924,27,27,no_gain
fine0,171,span,13,13,2,0.9438603375,27,27,no_gain
fine0,79,span,23,23,1,-0.060392797,27,24,keep
fine0,98,0,12,12,2,0.5663162025,24,22,keep
fine1,258,0,15,14,0,0.17609523900000001,22,20,keep
fine0,192,0,38,35,2,1.057123578,20,19,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
