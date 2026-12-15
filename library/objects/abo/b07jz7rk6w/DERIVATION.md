# ABO B07JZ7RK6W: brown and black bar cart

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 192 → 70. Baseline covered scan area 3.8597983 of 3.9116759 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,36,0,41,41,1,-0.09999389600000001,192,176,keep
fine1,35,1,37,37,0,-0.33025436399999997,176,173,keep
fine1,35,0,39,38,0,-0.33025436399999997,173,167,keep
fine1,38,1,38,51,0,0.0,167,167,no_gain
fine1,39,1,38,51,0,0.11008478799999996,167,166,keep
fine1,38,0,41,53,0,0.0,166,166,no_gain
fine1,39,0,41,53,0,0.11008478799999996,166,164,keep
fine0,40,0,46,49,1,0.09999389599999998,164,150,keep
fine1,36,1,44,40,0,-0.22016957599999998,150,142,keep
fine1,36,0,43,39,0,-0.22016957599999998,142,134,keep
fine0,58,0,48,58,1,-0.049996948000000006,134,124,keep
fine1,38,1,38,54,0,0.0,124,120,keep
fine1,37,1,47,61,0,-0.11008478799999999,120,116,keep
fine1,37,0,45,63,0,-0.11008478799999999,116,112,keep
fine1,38,0,42,56,0,0.0,112,102,keep
fine1,40,1,50,69,0,0.22016957599999992,102,90,keep
fine1,40,0,47,71,0,0.22016957599999992,90,74,keep
fine1,46,1,51,74,0,0.11008478799999996,74,70,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
