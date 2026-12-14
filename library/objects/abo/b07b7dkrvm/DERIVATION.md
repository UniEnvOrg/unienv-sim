# ABO B07B7DKRVM: cream office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 270 → 54. Baseline covered scan area 3.8821381 of 3.8848510 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,31,span,0,0,0,-0.05676094269999998,270,176,keep
fine0,133,1,15,14,2,0.5047207449999999,176,172,keep
fine0,133,1,13,12,2,0.5047207449999999,172,167,keep
coarse1,31,span,11,10,0,-0.05676094269999998,167,138,keep
fine0,134,1,18,51,2,0.5047207449999999,138,,degenerate
fine0,141,1,18,51,2,0.5299567822499998,138,133,keep
fine0,139,1,52,47,2,0.5047207449999999,133,128,keep
fine0,146,1,0,48,2,0.5299567822499998,128,116,keep
fine0,149,1,20,57,1,-0.07023429799999999,116,109,keep
fine0,133,1,53,46,2,0.5047207449999999,109,101,keep
fine0,142,1,16,53,1,-0.07023429799999999,101,86,keep
coarse0,10,span,7,5,1,0.1966560343999999,86,76,keep
fine0,208,1,1,61,2,0.7570811174999998,76,71,keep
coarse0,1,span,13,9,1,-0.24582004299999993,71,69,keep
coarse1,3,span,10,6,0,-0.17028282809999995,69,69,no_gain
coarse1,4,span,10,6,0,-0.11352188539999997,69,67,keep
coarse1,3,span,12,7,0,-0.17028282809999995,67,61,keep
coarse0,2,span,16,73,1,-0.19665603439999996,61,54,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
