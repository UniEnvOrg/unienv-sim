# ABO B07HSJQ3DB: tan tiered cart

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 493 → 493. Baseline covered scan area 2.7381005 of 2.7515256 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,0,10,10,2,0.07886446424999999,493,493,no_gain
fine0,35,0,10,10,2,0.15772892849999998,493,493,no_gain
fine0,42,0,10,10,2,0.18401708324999996,493,493,no_gain
fine0,49,0,10,10,2,0.21030523799999998,493,493,no_gain
fine0,56,0,10,10,2,0.23659339274999996,493,493,no_gain
fine0,63,0,10,10,2,0.2628815474999999,493,493,no_gain
fine0,70,0,10,10,2,0.28916970224999994,493,493,no_gain
fine0,77,0,10,10,2,0.31545785699999995,493,493,no_gain
fine0,84,0,10,10,2,0.34174601174999997,493,493,no_gain
fine0,91,0,10,10,2,0.3680341664999999,493,493,no_gain
fine0,98,0,10,10,2,0.39432232125,493,493,no_gain
fine0,112,0,10,10,2,0.44689863074999997,493,493,no_gain
fine0,119,0,10,10,2,0.4731867855,493,493,no_gain
fine0,126,0,10,10,2,0.49947494024999994,493,493,no_gain
fine0,133,0,10,10,2,0.525763095,493,493,no_gain
fine0,140,0,10,10,2,0.5520512497499999,493,493,no_gain
fine0,147,0,10,10,2,0.5783394044999999,493,493,no_gain
fine0,154,0,10,10,2,0.6046275592499999,493,493,no_gain
fine0,161,0,10,10,2,0.6309157139999999,493,493,no_gain
fine0,168,0,10,10,2,0.6572038687499999,493,493,no_gain
fine0,175,0,10,10,2,0.6834920234999999,493,493,no_gain
fine0,182,0,10,10,2,0.7097801782499998,493,493,no_gain
fine0,196,0,10,10,2,0.7623564877499999,493,493,no_gain
fine0,203,0,10,10,2,0.7886446425,493,493,no_gain
fine0,211,0,10,10,2,0.8149327972499999,493,493,no_gain
fine0,219,0,10,10,2,0.8412209519999999,493,493,no_gain
fine0,14,1,9,9,2,0.07886446424999999,493,493,no_gain
fine0,35,1,9,9,2,0.15772892849999998,493,493,no_gain
fine0,42,1,9,9,2,0.18401708324999996,493,493,no_gain
fine0,49,1,9,9,2,0.21030523799999998,493,493,no_gain
fine0,56,1,9,9,2,0.23659339274999996,493,493,no_gain
fine0,63,1,9,9,2,0.2628815474999999,493,493,no_gain
fine0,70,1,9,9,2,0.28916970224999994,493,493,no_gain
fine0,77,1,9,9,2,0.31545785699999995,493,493,no_gain
fine0,84,1,9,9,2,0.34174601174999997,493,493,no_gain
fine0,91,1,9,9,2,0.3680341664999999,493,493,no_gain
fine0,98,1,9,9,2,0.39432232125,493,493,no_gain
fine0,112,1,9,9,2,0.44689863074999997,493,493,no_gain
fine0,119,1,9,9,2,0.4731867855,493,493,no_gain
fine0,126,1,9,9,2,0.49947494024999994,493,493,no_gain
fine0,133,1,9,9,2,0.525763095,493,493,no_gain
fine0,140,1,9,9,2,0.5520512497499999,493,493,no_gain
fine0,147,1,9,9,2,0.5783394044999999,493,493,no_gain
fine0,154,1,9,9,2,0.6046275592499999,493,493,no_gain
fine0,161,1,9,9,2,0.6309157139999999,493,493,no_gain
fine0,168,1,9,9,2,0.6572038687499999,493,493,no_gain
fine0,175,1,9,9,2,0.6834920234999999,493,493,no_gain
fine0,182,1,9,9,2,0.7097801782499998,493,493,no_gain
fine0,196,1,9,9,2,0.7623564877499999,493,493,no_gain
fine0,203,1,9,9,2,0.7886446425,493,493,no_gain
fine0,211,1,9,9,2,0.8149327972499999,493,493,no_gain
fine0,219,1,9,9,2,0.8412209519999999,493,493,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
