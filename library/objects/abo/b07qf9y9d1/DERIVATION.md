# ABO B07QF9Y9D1: white open bookcase

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 387 → 270. Baseline covered scan area 3.9603853 of 3.9640660 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,34,1,38,38,2,0.17631878,387,387,no_gain
fine0,37,1,38,38,2,0.21158253600000002,387,375,keep
fine0,34,0,41,40,2,0.17631878,375,375,no_gain
fine0,37,0,41,40,2,0.21158253600000002,375,351,keep
fine0,41,1,39,49,2,0.21158253600000002,351,,degenerate
fine0,47,1,39,49,2,0.246846292,351,347,keep
fine0,41,0,43,51,2,0.21158253600000002,347,,degenerate
fine0,47,0,43,51,2,0.246846292,347,339,keep
fine0,54,1,40,53,2,0.282110048,339,337,keep
fine0,54,0,45,55,2,0.282110048,337,333,keep
fine0,61,1,41,57,2,0.317373804,333,330,keep
fine0,61,0,47,59,2,0.317373804,330,324,keep
fine0,68,1,42,61,2,0.35263755999999996,324,322,keep
fine0,68,0,49,63,2,0.35263755999999996,322,318,keep
fine0,180,1,44,39,2,0.916857656,318,315,keep
fine0,180,0,52,41,2,0.916857656,315,309,keep
fine0,74,1,43,65,2,0.387901316,309,308,keep
fine0,74,0,52,67,2,0.387901316,308,306,keep
fine0,76,1,44,73,2,0.387901316,306,,degenerate
fine0,82,1,44,73,2,0.42316507200000003,306,306,no_gain
fine0,96,1,44,73,2,0.493692584,306,306,no_gain
fine0,100,1,44,73,2,0.52895634,306,294,keep
fine0,76,0,54,75,2,0.387901316,294,,degenerate
fine0,82,0,54,75,2,0.42316507200000003,294,294,no_gain
fine0,96,0,54,75,2,0.493692584,294,294,no_gain
fine0,100,0,54,75,2,0.52895634,294,270,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
