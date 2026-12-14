# ABO B07B4SC9TN: bronze metal bed

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 221 → 9. Baseline covered scan area 14.0188199 of 14.3007884 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,48,span,10,10,2,1.0617948792,221,166,keep
coarse1,39,span,12,11,2,1.0617948792,166,114,keep
coarse1,12,span,15,13,2,0.1917129643,114,107,keep
coarse1,0,span,14,12,2,0.1917129643,107,100,keep
fine1,237,span,11,49,0,0.5133332519999999,100,73,keep
fine1,231,span,14,51,0,-0.5133332519999999,73,46,keep
fine1,84,0,17,55,0,-0.5133332519999999,46,27,keep
fine1,90,0,20,53,0,0.5133332519999999,27,9,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
