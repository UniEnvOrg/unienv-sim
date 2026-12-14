# ABO B07B4N1RJP: slate blue loveseat sofa

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 21 → 13. Baseline covered scan area 9.2878371 of 9.2919037 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,35,1,41,41,1,-0.4524577259999998,21,21,no_gain
fine0,36,1,41,41,1,-0.30163848399999993,21,21,no_gain
fine0,37,1,41,41,1,-0.15081924199999996,21,21,no_gain
fine0,38,1,41,41,1,0.0,21,21,no_gain
fine0,39,1,41,41,1,0.1508192419999999,21,21,no_gain
fine0,40,1,41,41,1,0.3016384839999998,21,21,no_gain
fine0,41,1,41,41,1,0.4524577259999998,21,21,no_gain
fine1,39,span,41,41,0,0.10873112399999996,21,14,keep
coarse0,6,span,43,42,1,0.0,14,13,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4d49hd`. Separate package, not an alias.
