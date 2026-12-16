# ABO B07MM5DHSC: white and teal bed with patterned headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 92 → 69. Baseline covered scan area 48.9970075 of 49.0781581 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,0,span,10,10,0,-0.694250394,92,92,no_gain
fine1,1,span,10,10,0,-0.46283359600000007,92,92,no_gain
fine1,2,span,10,10,0,-0.23141679800000003,92,92,no_gain
fine1,3,span,10,10,0,0.0,92,92,no_gain
fine1,4,span,10,10,0,0.23141679799999995,92,92,no_gain
fine1,5,span,10,10,0,0.4628335959999999,92,92,no_gain
fine1,6,span,10,10,0,0.694250394,92,92,no_gain
fine1,0,span,9,9,0,-0.694250394,92,92,no_gain
fine1,1,span,9,9,0,-0.46283359600000007,92,92,no_gain
fine1,2,span,9,9,0,-0.23141679800000003,92,92,no_gain
fine1,3,span,9,9,0,0.0,92,92,no_gain
fine1,4,span,9,9,0,0.23141679799999995,92,92,no_gain
fine1,5,span,9,9,0,0.4628335959999999,92,92,no_gain
fine1,6,span,9,9,0,0.694250394,92,92,no_gain
fine1,0,span,11,11,0,-0.694250394,92,92,no_gain
fine1,1,span,11,11,0,-0.46283359600000007,92,92,no_gain
fine1,2,span,11,11,0,-0.23141679800000003,92,92,no_gain
fine1,3,span,11,11,0,0.0,92,92,no_gain
fine1,4,span,11,11,0,0.23141679799999995,92,92,no_gain
fine1,5,span,11,11,0,0.4628335959999999,92,92,no_gain
fine1,6,span,11,11,0,0.694250394,92,92,no_gain
fine0,147,1,29,29,1,-0.666676998,92,93,no_gain
fine0,148,0,29,29,1,-0.4444513320000001,92,92,no_gain
fine0,149,span,29,29,1,-0.22222566600000004,92,87,keep
fine1,223,span,32,31,0,0.694250394,87,81,keep
fine0,147,1,29,48,1,-0.666676998,81,82,no_gain
fine0,148,0,29,48,1,-0.4444513320000001,81,81,no_gain
fine1,149,0,29,48,0,-0.23141679800000003,81,78,keep
fine1,223,0,4,4,0,0.694250394,78,76,keep
fine0,151,0,32,49,1,0.22222566599999996,76,74,keep
fine0,21,0,17,16,1,-0.666676998,74,72,keep
fine0,25,0,1,1,1,0.22222566599999996,72,70,keep
fine1,224,span,37,50,0,-0.694250394,70,71,no_gain
fine0,147,1,32,52,1,-0.666676998,70,71,no_gain
fine0,148,0,32,52,1,-0.4444513320000001,70,69,keep
fine1,224,1,5,54,0,-0.694250394,69,69,no_gain
fine1,150,0,35,56,0,0.0,69,72,no_gain
fine1,174,0,31,28,0,0.694250394,69,69,no_gain
fine0,147,1,32,62,1,-0.666676998,69,70,no_gain
```

Listing size disregarded: 0.07874 × 1.971 × 1.364 m vs scan 2.3142 × 2.2223 × 1.6014 m (category-size check).

Proxy geometry is approximate; local detail and openings may differ.
