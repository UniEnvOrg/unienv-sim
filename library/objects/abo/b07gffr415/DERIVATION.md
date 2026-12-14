# ABO B07GFFR415: grey platform bed

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 43 → 44 (budget 64). Lost through-rays and signed premature hits: 14 → 12. Baseline covered scan area 19.7398898 of 19.9348401 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,168,span,18,18,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,18,18,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,18,18,0,0.2800095919999999,14,14,no_gain
fine1,174,span,18,18,0,0.42001438799999996,14,14,no_gain
fine1,168,span,16,16,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,16,16,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,16,16,0,0.2800095919999999,14,14,no_gain
fine1,174,span,16,16,0,0.42001438799999996,14,14,no_gain
fine1,168,span,20,20,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,20,20,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,20,20,0,0.2800095919999999,14,14,no_gain
fine1,174,span,20,20,0,0.42001438799999996,14,,degenerate
fine1,168,span,14,14,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,14,14,0,-0.28000959200000003,14,,degenerate
fine1,173,span,14,14,0,0.2800095919999999,14,14,no_gain
fine1,174,span,14,14,0,0.42001438799999996,14,14,no_gain
fine1,168,span,12,12,0,-0.42001438799999996,14,,degenerate
fine1,169,span,12,12,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,12,12,0,0.2800095919999999,14,14,no_gain
fine1,174,span,12,12,0,0.42001438799999996,14,14,no_gain
fine1,168,span,23,23,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,23,23,0,-0.28000959200000003,14,,degenerate
fine1,173,span,23,23,0,0.2800095919999999,14,14,no_gain
fine1,174,span,23,23,0,0.42001438799999996,14,,degenerate
fine1,168,span,21,21,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,21,21,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,21,21,0,0.2800095919999999,14,14,no_gain
fine1,174,span,21,21,0,0.42001438799999996,14,14,no_gain
fine1,168,span,25,25,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,25,25,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,25,25,0,0.2800095919999999,14,14,no_gain
fine1,174,span,25,25,0,0.42001438799999996,14,14,no_gain
fine1,168,span,24,24,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,24,24,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,24,24,0,0.2800095919999999,14,14,no_gain
fine1,174,span,24,24,0,0.42001438799999996,14,14,no_gain
fine1,168,span,28,28,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,28,28,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,28,28,0,0.2800095919999999,14,14,no_gain
fine1,174,span,28,28,0,0.42001438799999996,14,14,no_gain
fine1,168,span,19,19,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,19,19,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,19,19,0,0.2800095919999999,14,14,no_gain
fine1,174,span,19,19,0,0.42001438799999996,14,14,no_gain
fine1,168,span,22,22,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,22,22,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,22,22,0,0.2800095919999999,14,14,no_gain
fine1,174,span,22,22,0,0.42001438799999996,14,14,no_gain
fine1,168,span,26,26,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,26,26,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,26,26,0,0.2800095919999999,14,14,no_gain
fine1,174,span,26,26,0,0.42001438799999996,14,14,no_gain
fine1,168,span,27,27,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,27,27,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,27,27,0,0.2800095919999999,14,14,no_gain
fine1,174,span,27,27,0,0.42001438799999996,14,14,no_gain
fine1,168,span,17,17,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,17,17,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,17,17,0,0.2800095919999999,14,14,no_gain
fine1,174,span,17,17,0,0.42001438799999996,14,14,no_gain
fine1,168,span,15,15,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,15,15,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,15,15,0,0.2800095919999999,14,14,no_gain
fine1,174,span,15,15,0,0.42001438799999996,14,14,no_gain
fine1,168,span,13,13,0,-0.42001438799999996,14,14,no_gain
fine1,169,span,13,13,0,-0.28000959200000003,14,14,no_gain
fine1,173,span,13,13,0,0.2800095919999999,14,14,no_gain
fine1,174,span,13,13,0,0.42001438799999996,14,14,no_gain
fine1,170,1,29,29,0,-0.14000479600000001,14,12,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
