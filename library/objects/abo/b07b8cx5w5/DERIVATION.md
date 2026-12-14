# ABO B07B8CX5W5: gold rolling cart

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 32 → 32 (budget 64). Lost through-rays and signed premature hits: 1541 → 1541. Baseline covered scan area 1.3183101 of 1.3202957 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,6,6,2,0.0988873795,1541,1541,no_gain
coarse0,13,span,6,6,2,0.243415088,1541,1541,no_gain
coarse0,26,span,6,6,2,0.4031562395,1541,1541,no_gain
coarse0,39,span,6,6,2,0.547683948,1541,1541,no_gain
fine0,21,0,6,6,2,0.07606721500000001,1541,1541,no_gain
fine0,28,span,6,6,2,0.09508401875,1541,1541,no_gain
fine0,35,span,6,6,2,0.11410082249999999,1541,1541,no_gain
fine0,42,span,6,6,2,0.13311762624999998,1541,1541,no_gain
fine0,49,span,6,6,2,0.15213443,1541,1541,no_gain
fine0,56,span,6,6,2,0.17115123375,1541,1541,no_gain
fine0,63,span,6,6,2,0.19016803749999997,1541,1541,no_gain
fine0,70,span,6,6,2,0.20918484124999998,1541,1541,no_gain
fine0,77,span,6,6,2,0.22820164499999998,1541,1541,no_gain
fine0,84,span,6,6,2,0.24721844875,1541,1541,no_gain
fine0,91,span,6,6,2,0.26623525249999996,1541,1541,no_gain
fine0,98,span,6,6,2,0.28525205625,1541,1541,no_gain
fine0,105,span,6,6,2,0.30426886,1541,1541,no_gain
fine0,112,span,6,6,2,0.32328566375,1541,1541,no_gain
fine0,119,span,6,6,2,0.3423024675,1541,1541,no_gain
fine0,126,span,6,6,2,0.36131927124999996,1541,1541,no_gain
fine0,133,span,6,6,2,0.380336075,1541,1541,no_gain
fine0,140,span,6,6,2,0.3993528787499999,1541,1541,no_gain
fine0,147,span,6,6,2,0.41836968249999995,1541,1541,no_gain
fine0,154,span,6,6,2,0.43738648625,1541,1541,no_gain
fine0,161,span,6,6,2,0.45640328999999996,1541,1541,no_gain
fine0,168,span,6,6,2,0.47542009375,1541,1541,no_gain
fine0,175,span,6,6,2,0.4944368975,1541,1541,no_gain
fine0,182,span,6,6,2,0.5134537012499999,1541,1541,no_gain
fine0,189,span,6,6,2,0.5324705049999999,1541,1541,no_gain
fine0,196,span,6,6,2,0.55148730875,1541,1541,no_gain
fine0,203,span,6,6,2,0.5705041125,1541,1541,no_gain
fine0,210,span,6,6,2,0.5895209162499999,1541,1541,no_gain
fine0,217,span,6,6,2,0.60853772,1541,1541,no_gain
fine0,224,span,6,6,2,0.62755452375,1541,1541,no_gain
fine0,231,span,6,6,2,0.6465713275,1541,1541,no_gain
fine0,245,span,6,6,2,0.684604935,1541,1541,no_gain
fine0,252,span,6,6,2,0.7036217387499999,1541,1541,no_gain
fine0,259,span,6,6,2,0.7226385424999999,1541,1541,no_gain
fine0,266,span,6,6,2,0.74165534625,1541,1541,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
