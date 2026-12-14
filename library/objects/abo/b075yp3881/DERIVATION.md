# ABO B075YP3881: brown tiered cart

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 59 (budget 64). Lost through-rays and signed premature hits: 140 → 33. Baseline covered scan area 3.0530921 of 3.0606182 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,50,span,1,1,2,0.5750329104,140,135,keep
fine0,98,span,0,0,2,0.2994963075,135,129,keep
coarse0,39,span,4,2,2,0.5750329104,129,124,keep
fine0,223,span,3,49,2,0.638925456,124,112,keep
fine0,217,span,6,53,2,0.638925456,112,103,keep
fine0,112,span,1,51,1,-0.12465727199999999,103,91,keep
fine0,105,span,9,3,2,0.319462728,91,82,keep
fine0,111,span,11,4,2,0.319462728,82,73,keep
fine0,231,span,8,57,1,-0.12465727199999999,73,58,keep
fine0,237,span,5,55,1,0.12465727199999999,58,43,keep
coarse0,25,span,19,9,1,0.17452018079999998,43,33,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
