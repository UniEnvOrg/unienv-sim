# ABO B07B8445BB: tan round stool

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

46 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 17 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 29 → 46 (budget 64). Lost through-rays and signed premature hits: 181 → 56. Baseline covered scan area 0.2925648 of 0.2925648 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,24,span,27,27,2,0.19519609599999999,181,171,keep
coarse0,14,span,0,0,2,0.19519609599999999,171,162,keep
coarse0,36,span,29,30,2,0.323293534,162,135,keep
coarse0,28,span,1,32,2,0.323293534,135,107,keep
fine1,62,1,25,23,2,0.13724725499999998,107,102,keep
fine0,155,0,23,21,2,0.35074298499999995,102,98,keep
fine1,69,0,29,25,2,0.15249694999999996,98,95,keep
fine1,152,0,27,38,2,0.33549328999999994,95,90,keep
fine1,159,0,31,42,2,0.35074298499999995,90,85,keep
fine0,166,0,22,20,2,0.36599267999999996,85,81,keep
fine0,173,0,37,34,2,0.38124237499999997,81,79,keep
fine0,104,0,36,33,2,0.228745425,79,72,keep
fine1,166,0,29,44,2,0.36599267999999996,72,70,keep
fine1,162,0,26,22,2,0.36599267999999996,70,67,keep
fine1,84,1,42,28,2,0.198246035,67,66,keep
fine1,169,0,43,58,2,0.38124237499999997,66,62,keep
fine0,112,0,1,35,2,0.25924481499999996,62,56,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
