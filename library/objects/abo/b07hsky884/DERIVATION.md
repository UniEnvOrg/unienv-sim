# ABO B07HSKY884: dark brown open bookcase

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 40 → 52 (budget 64). Lost through-rays and signed premature hits: 755 → 14. Baseline covered scan area 4.1322991 of 4.1444716 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,16,1,13,13,0,-0.14027335600000002,755,461,keep
fine1,16,0,12,12,0,-0.14027335600000002,461,323,keep
fine1,17,0,13,43,2,0.07972432649999998,323,243,keep
fine1,17,1,16,41,2,0.07972432649999998,243,206,keep
fine1,29,1,15,40,2,0.1328738775,206,168,keep
fine1,29,0,12,42,2,0.1328738775,168,151,keep
fine1,33,1,19,47,2,0.1328738775,151,117,keep
fine1,33,0,15,45,2,0.1328738775,117,102,keep
fine1,49,1,18,49,2,0.21259820399999996,102,72,keep
fine1,55,1,22,53,2,0.21259820399999996,72,42,keep
fine1,49,0,13,51,2,0.21259820399999996,42,28,keep
fine1,55,0,17,55,2,0.21259820399999996,28,14,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
