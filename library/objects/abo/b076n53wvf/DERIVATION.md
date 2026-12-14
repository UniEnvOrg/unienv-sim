# ABO B076N53WVF: brown office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

53 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 53 (budget 64). Lost through-rays and signed premature hits: 142 → 21. Baseline covered scan area 2.2346463 of 2.2439459 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,2,2,0,-0.10560247039999998,142,117,keep
coarse1,44,span,3,49,2,0.6639184007999998,117,65,keep
fine0,161,1,3,50,1,-0.21801822899999995,65,38,keep
fine0,196,1,5,51,1,-0.21801822899999995,38,,degenerate
fine0,197,1,5,51,1,-0.14534548599999997,38,,degenerate
fine0,198,1,5,51,1,-0.07267274299999998,38,,degenerate
fine0,199,1,5,51,1,0.0,38,,degenerate
fine0,200,1,5,51,1,0.07267274299999997,38,,degenerate
fine0,201,1,5,51,1,0.14534548599999994,38,,degenerate
fine0,202,1,5,51,1,0.21801822899999995,38,,degenerate
fine1,200,span,5,51,0,0.07543033599999997,38,35,keep
fine0,196,1,6,55,1,-0.21801822899999995,35,21,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
