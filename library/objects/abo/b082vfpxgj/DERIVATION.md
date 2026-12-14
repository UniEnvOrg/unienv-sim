# ABO B082VFPXGJ: grey patio chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 216 → 49. Baseline covered scan area 2.9284348 of 2.9480039 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,49,span,4,4,1,-0.19507199999999997,216,198,keep
fine1,1,span,9,8,0,-0.157480006,198,185,keep
fine1,1,span,8,7,0,-0.157480006,185,156,keep
fine1,6,1,9,53,0,0.23622000899999995,156,130,keep
fine1,6,0,12,51,0,0.23622000899999995,130,92,keep
fine0,54,span,5,49,1,0.13004799999999997,92,71,keep
fine0,63,0,25,19,1,-0.19507199999999997,71,65,keep
fine0,67,0,26,61,1,0.06502399999999998,65,61,keep
fine0,84,1,24,18,1,-0.19507199999999997,61,58,keep
fine0,70,1,7,5,1,-0.19507199999999997,58,56,keep
fine1,169,1,0,0,0,-0.157480006,56,54,keep
fine1,169,0,2,1,0,-0.157480006,54,49,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
