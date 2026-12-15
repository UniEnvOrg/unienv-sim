# ABO B07HSCRFTN: light wood writing desk

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 550 → 550. Baseline covered scan area 3.9975902 of 4.0006577 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,3,span,0,0,2,0.1378719303,550,550,no_gain
coarse0,16,span,0,0,2,0.3393770592,550,550,no_gain
coarse0,30,span,0,0,2,0.5620932543,550,550,no_gain
coarse0,44,span,0,0,2,0.7635983832,550,550,no_gain
fine0,1,span,0,0,2,0.02651383275,550,550,no_gain
fine0,8,span,0,0,2,0.0530276655,550,550,no_gain
fine0,15,span,0,0,2,0.07954149825,550,550,no_gain
fine0,22,span,0,0,2,0.106055331,550,550,no_gain
fine0,29,span,0,0,2,0.13256916375,550,550,no_gain
fine0,36,span,0,0,2,0.1590829965,550,550,no_gain
fine0,43,span,0,0,2,0.18559682924999998,550,550,no_gain
fine0,50,span,0,0,2,0.21211066199999998,550,550,no_gain
fine0,57,span,0,0,2,0.23862449474999997,550,550,no_gain
fine0,64,span,0,0,2,0.26513832749999994,550,550,no_gain
fine0,71,span,0,0,2,0.29165216024999996,550,550,no_gain
fine0,78,span,0,0,2,0.318165993,550,550,no_gain
fine0,85,span,0,0,2,0.34467982575,550,550,no_gain
fine0,92,span,0,0,2,0.37119365849999997,550,550,no_gain
fine0,99,span,0,0,2,0.39770749125,550,550,no_gain
fine0,106,span,0,0,2,0.42422132399999996,550,550,no_gain
fine0,114,span,0,0,2,0.45073515675,550,550,no_gain
fine0,121,span,0,0,2,0.4772489895,550,550,no_gain
fine0,128,span,0,0,2,0.5037628222499999,550,550,no_gain
fine0,135,span,0,0,2,0.530276655,550,550,no_gain
fine0,142,span,0,0,2,0.5567904877499998,550,550,no_gain
fine0,149,span,0,0,2,0.5833043204999999,550,550,no_gain
fine0,156,span,0,0,2,0.6098181532499999,550,550,no_gain
fine0,163,span,0,0,2,0.636331986,550,550,no_gain
fine0,170,span,0,0,2,0.6628458187499999,550,550,no_gain
fine0,177,span,0,0,2,0.6893596515,550,550,no_gain
fine0,184,span,0,0,2,0.7158734842499999,550,550,no_gain
fine0,191,span,0,0,2,0.7423873169999999,550,550,no_gain
fine0,198,span,0,0,2,0.7689011497499999,550,550,no_gain
fine0,205,span,0,0,2,0.7954149825,550,550,no_gain
fine0,212,span,0,0,2,0.8219288152499998,550,550,no_gain
coarse0,3,span,1,1,2,0.1378719303,550,550,no_gain
coarse0,16,span,1,1,2,0.3393770592,550,550,no_gain
coarse0,30,span,1,1,2,0.5620932543,550,550,no_gain
coarse0,44,span,1,1,2,0.7635983832,550,550,no_gain
fine0,1,span,1,1,2,0.02651383275,550,550,no_gain
fine0,8,span,1,1,2,0.0530276655,550,550,no_gain
fine0,15,span,1,1,2,0.07954149825,550,550,no_gain
fine0,22,span,1,1,2,0.106055331,550,550,no_gain
fine0,29,span,1,1,2,0.13256916375,550,550,no_gain
fine0,36,span,1,1,2,0.1590829965,550,550,no_gain
fine0,43,span,1,1,2,0.18559682924999998,550,550,no_gain
fine0,50,span,1,1,2,0.21211066199999998,550,550,no_gain
fine0,57,span,1,1,2,0.23862449474999997,550,550,no_gain
fine0,64,span,1,1,2,0.26513832749999994,550,550,no_gain
fine0,71,span,1,1,2,0.29165216024999996,550,550,no_gain
fine0,78,span,1,1,2,0.318165993,550,550,no_gain
fine0,85,span,1,1,2,0.34467982575,550,550,no_gain
fine0,92,span,1,1,2,0.37119365849999997,550,550,no_gain
fine0,99,span,1,1,2,0.39770749125,550,550,no_gain
fine0,106,span,1,1,2,0.42422132399999996,550,550,no_gain
fine0,114,span,1,1,2,0.45073515675,550,550,no_gain
fine0,121,span,1,1,2,0.4772489895,550,550,no_gain
fine0,128,span,1,1,2,0.5037628222499999,550,550,no_gain
fine0,135,span,1,1,2,0.530276655,550,550,no_gain
fine0,142,span,1,1,2,0.5567904877499998,550,550,no_gain
fine0,149,span,1,1,2,0.5833043204999999,550,550,no_gain
fine0,156,span,1,1,2,0.6098181532499999,550,550,no_gain
fine0,163,span,1,1,2,0.636331986,550,550,no_gain
fine0,170,span,1,1,2,0.6628458187499999,550,550,no_gain
fine0,177,span,1,1,2,0.6893596515,550,550,no_gain
fine0,184,span,1,1,2,0.7158734842499999,550,550,no_gain
fine0,191,span,1,1,2,0.7423873169999999,550,550,no_gain
fine0,198,span,1,1,2,0.7689011497499999,550,550,no_gain
fine0,205,span,1,1,2,0.7954149825,550,550,no_gain
fine0,212,span,1,1,2,0.8219288152499998,550,550,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
