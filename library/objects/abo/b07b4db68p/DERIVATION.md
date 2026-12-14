# ABO B07B4DB68P: grey upholstered sofa

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 19 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 53 → 27. Baseline covered scan area 13.3596667 of 13.3596739 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,175,1,23,23,1,-0.26974797,53,53,no_gain
fine0,176,1,23,23,1,-0.17983198,53,53,no_gain
fine0,177,1,23,23,1,-0.08991599,53,52,keep
fine0,175,0,19,19,1,-0.26974797,52,52,no_gain
fine0,176,0,19,19,1,-0.17983198,52,52,no_gain
fine0,177,0,19,19,1,-0.08991599,52,51,keep
fine0,178,1,25,49,1,0.0,51,51,no_gain
fine0,179,1,25,49,1,0.08991598999999999,51,50,keep
fine0,175,1,15,15,1,-0.26974797,50,46,keep
fine0,175,0,14,14,1,-0.26974797,46,40,keep
fine0,176,1,17,55,1,-0.17983198,40,35,keep
fine0,176,0,15,57,1,-0.17983198,35,27,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
