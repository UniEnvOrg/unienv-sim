# ABO B07J2R9Y4W: tan accent chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 143 → 14. Baseline covered scan area 6.4952425 of 6.4952425 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,168,0,20,20,0,-0.27593424,143,126,keep
fine1,171,0,21,49,0,0.0,126,111,keep
fine1,173,0,22,51,2,0.49828615,111,91,keep
fine1,186,0,23,53,0,0.09197807999999998,91,78,keep
fine1,187,0,24,55,0,0.18395615999999995,78,65,keep
fine1,183,0,21,50,2,0.5381490419999999,65,47,keep
coarse0,0,span,3,3,1,-0.3831632154,47,47,no_gain
coarse0,2,span,3,3,1,-0.25544214359999995,47,42,keep
coarse0,0,span,2,2,1,-0.3831632154,42,39,keep
fine0,28,0,3,63,1,-0.273688011,39,24,keep
fine1,230,0,29,57,2,0.6577377179999999,24,24,no_gain
fine1,237,0,29,57,2,0.677669164,24,24,no_gain
fine1,244,0,29,57,2,0.69760061,24,24,no_gain
fine1,251,0,29,57,2,0.7175320559999999,24,24,no_gain
fine1,258,0,29,57,2,0.737463502,24,24,no_gain
fine1,265,0,29,57,2,0.757394948,24,24,no_gain
fine1,272,0,29,57,2,0.777326394,24,24,no_gain
fine0,59,1,52,43,1,0.0,24,22,keep
fine0,59,0,55,45,1,0.0,22,21,keep
fine0,60,1,53,67,1,0.09122933699999998,21,19,keep
fine0,60,0,57,69,1,0.09122933699999998,19,18,keep
coarse0,0,span,5,60,2,0.1036435192,18,17,keep
fine0,61,1,55,71,1,0.18245867399999996,17,16,keep
fine0,61,0,60,73,1,0.18245867399999996,16,14,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07j2r9tvf`. Separate package, not an alias.
