# ABO B072JG3WK1: navy accent chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 169 → 153. Baseline covered scan area 4.3842856 of 4.3842856 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,37,span,16,16,0,0.25730432699999983,169,169,no_gain
coarse1,46,span,16,16,0,0.051460865399999944,169,169,no_gain
coarse1,47,span,16,16,0,0.10292173079999994,169,169,no_gain
coarse1,48,span,16,16,0,0.15438259619999994,169,169,no_gain
fine0,140,1,16,16,1,-0.24085235399999994,169,169,no_gain
fine0,141,1,16,16,1,-0.16056823599999998,169,169,no_gain
fine0,142,1,16,16,1,-0.08028411799999999,169,169,no_gain
fine0,143,1,16,16,1,0.0,169,169,no_gain
fine0,144,1,16,16,1,0.08028411799999996,169,169,no_gain
fine0,145,1,16,16,1,0.16056823599999992,169,169,no_gain
fine0,146,1,16,16,1,0.24085235399999994,169,169,no_gain
fine1,194,span,16,16,0,0.14703104399999992,169,169,no_gain
fine1,200,span,16,16,0,0.07351552199999996,169,169,no_gain
fine1,206,span,16,16,0,0.0,169,169,no_gain
fine1,219,span,16,16,0,-0.07351552199999999,169,169,no_gain
fine1,232,span,16,16,0,-0.14703104399999997,169,169,no_gain
fine1,245,span,16,16,0,-0.22054656599999992,169,169,no_gain
coarse1,46,span,4,4,0,0.051460865399999944,169,168,keep
coarse1,46,span,11,10,0,0.051460865399999944,168,155,keep
coarse1,37,span,23,21,0,0.25730432699999983,155,155,no_gain
coarse1,46,span,23,21,0,0.051460865399999944,155,153,keep
fine1,206,span,4,48,0,0.0,153,153,no_gain
fine1,219,span,4,48,0,-0.07351552199999999,153,153,no_gain
fine1,232,span,4,48,0,-0.14703104399999997,153,153,no_gain
fine1,245,span,4,48,0,-0.22054656599999992,153,153,no_gain
fine1,206,span,11,50,0,0.0,153,153,no_gain
fine1,219,span,11,50,0,-0.07351552199999999,153,153,no_gain
fine1,232,span,11,50,0,-0.14703104399999997,153,153,no_gain
fine1,245,span,11,50,0,-0.22054656599999992,153,153,no_gain
coarse1,37,span,9,8,0,0.25730432699999983,153,153,no_gain
coarse1,46,span,9,8,0,0.051460865399999944,153,153,no_gain
coarse1,47,span,9,8,0,0.10292173079999994,153,153,no_gain
fine1,194,span,9,8,0,0.14703104399999992,153,153,no_gain
fine1,200,span,9,8,0,0.07351552199999996,153,153,no_gain
fine1,206,span,9,8,0,0.0,153,153,no_gain
coarse1,37,span,10,9,0,0.25730432699999983,153,153,no_gain
coarse1,46,span,10,9,0,0.051460865399999944,153,153,no_gain
coarse1,47,span,10,9,0,0.10292173079999994,153,153,no_gain
fine1,194,span,10,9,0,0.14703104399999992,153,153,no_gain
fine1,200,span,10,9,0,0.07351552199999996,153,153,no_gain
fine1,206,span,10,9,0,0.0,153,153,no_gain
coarse1,37,span,39,36,0,0.25730432699999983,153,153,no_gain
fine1,194,0,39,36,0,0.14703104399999992,153,153,no_gain
fine1,200,0,39,36,0,0.07351552199999996,153,153,no_gain
fine1,206,0,39,36,0,0.0,153,153,no_gain
coarse1,37,span,40,37,0,0.25730432699999983,153,153,no_gain
fine1,194,1,40,37,0,0.14703104399999992,153,153,no_gain
fine1,200,1,40,37,0,0.07351552199999996,153,153,no_gain
fine1,206,1,40,37,0,0.0,153,153,no_gain
coarse1,37,span,24,53,2,0.4641299410999999,153,153,no_gain
coarse1,37,span,1,1,2,0.4641299410999999,153,153,no_gain
coarse1,37,span,0,0,2,0.4641299410999999,153,153,no_gain
fine1,194,span,5,49,0,0.14703104399999992,153,153,no_gain
fine1,194,span,12,51,0,0.14703104399999992,153,153,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07124wczy`. Separate package, not an alias.
