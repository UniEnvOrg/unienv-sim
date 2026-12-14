# ABO B07HSKXDVH: brown tiered cart

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 330 → 167. Baseline covered scan area 2.4986033 of 2.5135199 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,60,0,0,0,2,0.33333732,330,330,no_gain
fine0,67,0,0,0,2,0.37037479999999995,330,330,no_gain
fine0,74,0,0,0,2,0.40741227999999996,330,329,keep
fine0,95,0,1,49,2,0.5185247199999999,329,329,no_gain
fine0,102,0,1,49,2,0.5555622,329,329,no_gain
fine0,109,0,1,49,2,0.59259968,329,329,no_gain
fine0,116,0,1,49,2,0.62963716,329,329,no_gain
fine0,123,0,1,49,2,0.66667464,329,329,no_gain
fine0,130,0,1,49,2,0.7037121199999999,329,329,no_gain
fine0,137,0,1,49,2,0.7407496,329,329,no_gain
fine0,151,0,1,49,2,0.8148245599999999,329,329,no_gain
fine0,158,0,1,49,2,0.85186204,329,329,no_gain
fine0,165,0,1,49,2,0.8888995199999999,329,329,no_gain
fine0,172,0,1,49,2,0.925937,329,329,no_gain
fine0,179,0,1,49,2,0.9629744800000001,329,329,no_gain
fine0,186,0,1,49,2,1.00001196,329,329,no_gain
fine0,193,0,1,49,2,1.0370494399999999,329,329,no_gain
fine0,200,0,1,49,2,1.07408692,329,329,no_gain
fine0,214,0,1,49,2,1.14816188,329,329,no_gain
fine0,221,0,1,49,2,1.18519936,329,329,no_gain
fine0,228,1,1,49,2,1.2222368399999999,329,329,no_gain
fine0,235,1,1,49,2,1.25927432,329,329,no_gain
fine0,105,0,46,45,2,0.59259968,329,316,keep
fine0,28,0,3,2,1,-0.092290656,316,304,keep
fine0,28,0,2,1,1,-0.092290656,304,284,keep
fine0,118,0,47,44,2,0.62963716,284,275,keep
fine0,112,0,51,46,2,0.62963716,275,264,keep
fine0,147,0,50,51,2,0.8148245599999999,264,255,keep
fine0,154,0,53,59,2,0.85186204,255,246,keep
fine0,160,0,48,57,2,0.85186204,246,239,keep
fine0,30,0,5,53,2,0.1851874,239,235,keep
fine0,30,0,3,55,2,0.1851874,235,231,keep
fine0,32,0,7,67,1,0.030763551999999993,231,214,keep
fine0,32,0,4,69,1,0.030763551999999993,214,190,keep
fine0,60,0,0,48,1,0.030763551999999993,190,178,keep
fine0,175,0,57,61,2,0.9629744800000001,178,174,keep
fine0,182,0,61,63,2,1.00001196,174,167,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
