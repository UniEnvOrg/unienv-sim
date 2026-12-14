# ABO B07NR2M291: black gaming chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

63 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 15 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 63 (budget 64). Lost through-rays and signed premature hits: 209 → 50. Baseline covered scan area 3.7704860 of 4.0254607 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,29,span,8,8,2,0.6889998091999999,209,176,keep
fine0,148,1,9,49,2,0.7149998019999998,176,167,keep
fine0,155,1,10,51,1,-0.145999992,167,124,keep
coarse0,4,span,0,0,1,-0.10219999439999997,124,114,keep
coarse0,8,span,1,55,1,0.1021999944,114,103,keep
fine0,173,1,13,53,2,0.8124997749999998,103,98,keep
coarse1,4,span,1,56,0,-0.09730000419999998,98,89,keep
fine0,208,1,15,59,2,0.9749997299999998,89,89,no_gain
fine0,215,1,15,59,2,1.0074997209999996,89,88,keep
fine0,20,span,3,57,1,0.21899998799999995,88,84,keep
fine0,14,span,0,54,1,-0.21899998799999995,84,72,keep
fine0,208,1,6,1,2,0.9749997299999998,72,70,keep
fine0,215,1,7,69,2,1.0074997209999996,70,69,keep
coarse1,7,span,3,61,0,0.04865000209999998,69,64,keep
fine0,229,1,21,63,1,0.14599999199999994,64,62,keep
fine0,230,1,9,71,2,1.0724997029999999,62,50,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hj66bll`. Separate package, not an alias.
