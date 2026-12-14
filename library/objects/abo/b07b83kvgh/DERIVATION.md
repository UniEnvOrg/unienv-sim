# ABO B07B83KVGH: brown tiered cart

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 59 (budget 64). Lost through-rays and signed premature hits: 383 → 247. Baseline covered scan area 2.9937946 of 2.9976951 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,18,span,2,2,2,0.2561054816,383,383,no_gain
fine0,58,span,2,2,2,0.18007416675,383,383,no_gain
fine0,65,span,2,2,2,0.20008240749999998,383,383,no_gain
fine0,72,span,2,2,2,0.22009064824999997,383,383,no_gain
fine0,79,span,2,2,2,0.24009888899999998,383,383,no_gain
fine0,86,span,2,2,2,0.26010712975,383,383,no_gain
fine0,93,span,2,2,2,0.28011537049999996,383,383,no_gain
fine0,100,span,2,2,2,0.30012361125,383,383,no_gain
fine0,107,span,2,2,2,0.320131852,383,383,no_gain
fine0,114,span,2,2,2,0.34014009275,383,383,no_gain
fine0,121,span,2,2,2,0.36014833350000003,383,383,no_gain
fine0,128,span,2,2,2,0.38015657425,383,383,no_gain
fine0,167,span,2,2,2,0.48019777799999996,383,380,keep
coarse0,18,span,2,48,2,0.2561054816,380,380,no_gain
fine0,58,span,2,48,2,0.18007416675,380,380,no_gain
fine0,65,span,2,48,2,0.20008240749999998,380,380,no_gain
fine0,72,span,2,48,2,0.22009064824999997,380,380,no_gain
fine0,79,span,2,48,2,0.24009888899999998,380,380,no_gain
fine0,86,span,2,48,2,0.26010712975,380,380,no_gain
fine0,93,span,2,48,2,0.28011537049999996,380,380,no_gain
fine0,100,span,2,48,2,0.30012361125,380,380,no_gain
fine0,107,span,2,48,2,0.320131852,380,380,no_gain
fine0,114,span,2,48,2,0.34014009275,380,380,no_gain
fine0,121,span,2,48,2,0.36014833350000003,380,380,no_gain
fine0,128,span,2,48,2,0.38015657425,380,380,no_gain
coarse0,13,span,0,0,2,0.2561054816,380,380,no_gain
coarse0,39,span,0,0,2,0.5762373336,380,344,keep
coarse0,13,span,2,1,2,0.2561054816,344,344,no_gain
fine0,56,span,2,1,2,0.18007416675,344,344,no_gain
fine0,63,span,2,1,2,0.20008240749999998,344,344,no_gain
fine0,70,span,2,1,2,0.22009064824999997,344,344,no_gain
fine0,77,span,2,1,2,0.24009888899999998,344,344,no_gain
fine0,84,span,2,1,2,0.26010712975,344,344,no_gain
fine0,91,span,2,1,2,0.28011537049999996,344,344,no_gain
fine0,98,span,2,1,2,0.30012361125,344,344,no_gain
fine0,105,span,2,1,2,0.320131852,344,344,no_gain
fine0,112,span,2,1,2,0.34014009275,344,344,no_gain
fine0,119,span,2,1,2,0.36014833350000003,344,344,no_gain
fine0,126,span,2,1,2,0.38015657425,344,344,no_gain
fine0,161,span,2,1,2,0.48019777799999996,344,344,no_gain
coarse0,21,span,48,46,2,0.2561054816,344,344,no_gain
fine0,60,span,48,46,2,0.18007416675,344,344,no_gain
fine0,67,span,48,46,2,0.20008240749999998,344,344,no_gain
fine0,74,span,48,46,2,0.22009064824999997,344,344,no_gain
fine0,81,span,48,46,2,0.24009888899999998,344,344,no_gain
fine0,88,span,48,46,2,0.26010712975,344,344,no_gain
fine0,95,span,48,46,2,0.28011537049999996,344,344,no_gain
fine0,102,span,48,46,2,0.30012361125,344,344,no_gain
fine0,109,span,48,46,2,0.320131852,344,344,no_gain
fine0,116,span,48,46,2,0.34014009275,344,344,no_gain
fine0,123,span,48,46,2,0.36014833350000003,344,344,no_gain
fine0,130,span,48,46,2,0.38015657425,344,344,no_gain
coarse0,13,span,0,50,2,0.2561054816,344,344,no_gain
fine0,56,span,0,50,2,0.18007416675,344,344,no_gain
fine0,63,span,0,50,2,0.20008240749999998,344,344,no_gain
fine0,70,span,0,50,2,0.22009064824999997,344,344,no_gain
fine0,77,span,0,50,2,0.24009888899999998,344,344,no_gain
fine0,84,span,0,50,2,0.26010712975,344,344,no_gain
fine0,91,span,0,50,2,0.28011537049999996,344,344,no_gain
fine0,98,span,0,50,2,0.30012361125,344,344,no_gain
fine0,105,span,0,50,2,0.320131852,344,344,no_gain
fine0,112,span,0,50,2,0.34014009275,344,344,no_gain
fine0,119,span,0,50,2,0.36014833350000003,344,344,no_gain
fine0,126,span,0,50,2,0.38015657425,344,344,no_gain
fine0,161,span,0,50,2,0.48019777799999996,344,344,no_gain
coarse0,39,span,5,3,2,0.5762373336,344,327,keep
coarse0,50,span,7,4,2,0.5762373336,327,312,keep
fine0,210,span,6,53,1,-0.12319524599999998,312,294,keep
fine0,216,span,9,55,1,0.12319524599999998,294,285,keep
coarse0,50,span,53,47,2,0.5762373336,285,277,keep
fine0,223,span,54,61,2,0.640263704,277,268,keep
fine0,224,span,1,51,2,0.66027194475,268,259,keep
fine0,237,span,56,63,1,0.12319524599999998,259,250,keep
fine0,238,span,2,65,1,-0.12319524599999998,250,247,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075yp3881`. Separate package, not an alias.
