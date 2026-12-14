# ABO B0716DKHS1: beige lounge chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 190 → 36. Baseline covered scan area 3.0483963 of 3.1102698 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,1,1,1,-0.29555421419999994,190,190,no_gain
coarse0,1,span,1,1,1,-0.24629517849999996,190,190,no_gain
coarse0,2,span,1,1,1,-0.19703614279999998,190,190,no_gain
coarse0,3,span,1,1,1,-0.14777710709999997,190,190,no_gain
coarse0,4,span,1,1,1,-0.09851807139999999,190,190,no_gain
coarse0,5,span,1,1,1,-0.04925903570000001,190,190,no_gain
coarse0,6,span,1,1,1,0.0,190,190,no_gain
coarse0,7,span,1,1,1,0.04925903569999995,190,190,no_gain
coarse0,8,span,1,1,1,0.09851807139999996,190,190,no_gain
coarse0,9,span,1,1,1,0.14777710709999997,190,190,no_gain
coarse0,10,span,1,1,1,0.19703614279999992,190,190,no_gain
coarse0,11,span,1,1,1,0.24629517849999993,190,190,no_gain
coarse0,12,span,1,1,1,0.29555421419999994,190,190,no_gain
coarse1,1,span,1,1,2,0.15124426979999997,190,183,keep
coarse0,0,span,0,0,1,-0.29555421419999994,183,170,keep
fine0,35,span,3,49,1,-0.21111015299999997,170,161,keep
coarse0,3,span,1,51,1,-0.14777710709999997,161,154,keep
coarse0,6,span,2,55,2,0.15124426979999997,154,135,keep
fine0,7,0,4,48,1,-0.21111015299999997,135,125,keep
coarse0,1,span,52,46,2,0.15124426979999997,125,87,keep
coarse0,8,span,54,47,2,0.15124426979999997,87,66,keep
fine0,9,0,5,59,1,-0.07037005099999999,66,64,keep
fine0,77,0,9,2,2,0.3490252379999999,64,64,no_gain
fine1,133,span,9,2,2,0.5817087299999999,64,64,no_gain
fine1,95,span,12,5,0,0.08754826199999996,64,58,keep
fine0,11,0,6,65,1,0.07037005099999998,58,58,no_gain
fine0,12,0,6,65,1,0.14074010199999995,58,58,no_gain
fine0,13,0,6,65,1,0.21111015299999997,58,58,no_gain
fine0,2,1,2,56,1,-0.07037005099999999,58,56,keep
fine0,112,1,18,9,1,-0.21111015299999997,56,49,keep
fine0,21,span,56,60,1,-0.21111015299999997,49,43,keep
fine1,67,span,0,50,2,0.2908543649999999,43,38,keep
fine0,3,1,4,69,1,0.0,38,37,keep
fine0,4,1,5,77,1,0.07037005099999998,37,36,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
