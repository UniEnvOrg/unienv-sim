# ABO B071W5VCVB: navy accent chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 48 → 15. Baseline covered scan area 6.0362147 of 6.0391534 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,194,0,0,0,0,0.28090501999999995,48,38,keep
fine0,175,0,3,2,2,0.5704336170000001,38,35,keep
fine0,261,0,6,4,2,0.833710671,35,35,no_gain
fine0,268,0,6,4,2,0.8556504254999999,35,35,no_gain
fine1,190,0,6,4,0,-0.28090502,35,30,keep
fine0,182,0,49,46,1,-0.30964451699999995,30,28,keep
fine0,35,1,2,1,1,-0.30964451699999995,28,23,keep
fine1,258,0,1,49,0,0.42135753000000004,23,20,keep
fine0,182,1,7,3,2,0.5923733714999999,20,15,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
