# ABO B07B4MKCLM: tan long upholstered storage ottoman with short dark feet

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

41 bounded convex pieces. Connected components subdivided by 26 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 41 (budget 64). Lost through-rays and signed premature hits: 40 → 22. Baseline covered scan area 4.2658089 of 4.2658089 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,70,0,9,9,1,-0.220560756,40,40,no_gain
fine0,71,span,9,9,1,-0.147040504,40,37,keep
fine0,72,span,10,36,1,-0.073520252,37,34,keep
fine0,73,span,11,38,1,0.0,34,31,keep
fine0,74,span,12,40,1,0.07352025199999998,31,28,keep
fine0,75,span,13,42,1,0.14704050399999996,28,25,keep
fine0,76,span,14,44,1,0.220560756,25,22,keep
fine0,70,0,9,35,1,-0.220560756,22,22,no_gain
fine1,70,span,9,35,0,-0.517823232,22,22,no_gain
fine1,71,span,9,35,0,-0.345215488,22,22,no_gain
fine1,72,span,9,35,0,-0.172607744,22,22,no_gain
fine1,73,span,9,35,0,0.0,22,22,no_gain
fine1,74,span,9,35,0,0.17260774399999998,22,22,no_gain
fine1,75,span,9,35,0,0.34521548799999996,22,22,no_gain
fine1,76,span,9,35,0,0.517823232,22,22,no_gain
fine1,70,span,15,46,0,-0.517823232,22,22,no_gain
fine1,71,span,15,46,0,-0.345215488,22,22,no_gain
fine1,72,span,15,46,0,-0.172607744,22,22,no_gain
fine1,73,span,15,46,0,0.0,22,22,no_gain
fine1,74,span,15,46,0,0.17260774399999998,22,22,no_gain
fine1,75,span,15,46,0,0.34521548799999996,22,22,no_gain
fine1,76,span,15,46,0,0.517823232,22,22,no_gain
```

Scale chosen nearest category prior; listing and scan inconsistent. Choice S, multiplier ×1; storage ottoman, n=31. Log distances S 0.073935388, L dropped, P 0.34457862.

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4mgbjd`. Separate package, not an alias.
