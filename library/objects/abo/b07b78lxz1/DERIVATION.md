# ABO B07B78LXZ1: brown kitchen island

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

45 bounded convex pieces. Connected components subdivided by 10 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 45 → 45 (budget 64). Lost through-rays and signed premature hits: 1032 → 1032. Baseline covered scan area 4.3577243 of 4.3602998 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,1,span,12,12,2,0.10785593130000001,1032,1032,no_gain
coarse0,14,span,12,12,2,0.2654915232,1032,1032,no_gain
coarse0,40,span,12,12,2,0.5973559272,1032,1032,no_gain
coarse1,1,span,12,12,0,-0.372634843,1032,1032,no_gain
coarse1,2,span,12,12,0,-0.2981078744,1032,1032,no_gain
coarse1,3,span,12,12,0,-0.2235809058,1032,1032,no_gain
coarse1,4,span,12,12,0,-0.1490539372,1032,1032,no_gain
coarse1,5,span,12,12,0,-0.07452696859999997,1032,1032,no_gain
coarse1,6,span,12,12,0,0.0,1032,1032,no_gain
coarse1,7,span,12,12,0,0.07452696860000008,1032,1032,no_gain
coarse1,8,span,12,12,0,0.14905393720000004,1032,1032,no_gain
coarse1,9,span,12,12,0,0.2235809058,1032,1032,no_gain
coarse1,10,span,12,12,0,0.2981078744000001,1032,1032,no_gain
coarse1,11,span,12,12,0,0.37263484300000005,1032,1032,no_gain
fine0,35,span,12,12,2,0.1244491515,1032,1032,no_gain
fine0,42,span,12,12,2,0.14519067675,1032,1032,no_gain
fine0,49,span,12,12,2,0.165932202,1032,1032,no_gain
fine0,56,span,12,12,2,0.18667372724999998,1032,1032,no_gain
fine0,63,span,12,12,2,0.20741525249999998,1032,1032,no_gain
fine0,70,span,12,12,2,0.22815677774999998,1032,1032,no_gain
fine0,77,span,12,12,2,0.248898303,1032,1032,no_gain
fine0,84,span,12,12,2,0.26963982825000005,1032,1032,no_gain
fine0,91,span,12,12,2,0.2903813535,1032,1032,no_gain
fine0,98,span,12,12,2,0.31112287875,1032,1032,no_gain
fine0,105,span,12,12,2,0.331864404,1032,1032,no_gain
fine0,112,span,12,12,2,0.35260592925,1032,1032,no_gain
fine0,119,span,12,12,2,0.3733474545,1032,1032,no_gain
fine0,126,span,12,12,2,0.39408897975,1032,1032,no_gain
fine0,147,span,12,12,2,0.45631355549999997,1032,1032,no_gain
fine0,154,span,12,12,2,0.47705508074999997,1032,1032,no_gain
fine0,161,span,12,12,2,0.497796606,1032,1032,no_gain
fine0,168,span,12,12,2,0.51853813125,1032,1032,no_gain
fine0,175,span,12,12,2,0.5392796565000001,1032,1032,no_gain
fine0,182,span,12,12,2,0.5600211817499999,1032,1032,no_gain
fine0,189,span,12,12,2,0.580762707,1032,1032,no_gain
fine0,196,span,12,12,2,0.60150423225,1032,1032,no_gain
fine0,203,span,12,12,2,0.6222457575,1032,1032,no_gain
fine1,35,span,12,12,0,-0.319401294,1032,1032,no_gain
fine1,36,span,12,12,0,-0.21293419600000002,1032,1032,no_gain
fine1,37,span,12,12,0,-0.10646709800000001,1032,1032,no_gain
fine1,39,span,12,12,0,0.10646709799999998,1032,1032,no_gain
fine1,40,span,12,12,0,0.21293419599999996,1032,1032,no_gain
fine1,41,span,12,12,0,0.319401294,1032,1032,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
