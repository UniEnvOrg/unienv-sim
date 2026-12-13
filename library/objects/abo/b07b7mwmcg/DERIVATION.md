# ABO B07B7MWMCG: amazon brand – stone & beam alicia contemporary office desk chair, washed off oak

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

62 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 14 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 62 (budget 64). Lost through-rays and signed premature hits: 207 → 44. Baseline covered scan area 2.8492835 of 2.8967102 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,148,1,20,20,1,-0.13122648599999998,207,194,keep
fine0,148,1,13,13,1,-0.13122648599999998,194,143,keep
coarse1,36,span,1,1,2,0.5115925540999999,143,129,keep
coarse1,36,span,4,3,2,0.5115925540999999,129,94,keep
fine0,195,1,24,49,2,0.6756882789999998,94,91,keep
fine0,209,1,25,57,1,0.19683972899999996,91,85,keep
coarse1,48,span,5,55,2,0.6949936583999998,85,85,no_gain
fine1,166,span,5,55,2,0.5791613819999999,85,85,no_gain
fine1,173,span,5,55,2,0.6032931062499999,85,85,no_gain
fine1,180,span,5,55,2,0.6274248304999999,85,85,no_gain
fine1,187,span,5,55,2,0.6515565547499997,85,85,no_gain
fine1,194,span,5,55,2,0.6756882789999998,85,85,no_gain
coarse1,48,span,2,53,2,0.6949936583999998,85,85,no_gain
fine1,166,span,2,53,2,0.5791613819999999,85,85,no_gain
fine1,173,span,2,53,2,0.6032931062499999,85,85,no_gain
fine1,180,span,2,53,2,0.6274248304999999,85,85,no_gain
fine1,187,span,2,53,2,0.6515565547499997,85,85,no_gain
fine1,194,span,2,53,2,0.6756882789999998,85,85,no_gain
coarse0,10,span,19,16,1,0.1837170804,85,74,keep
coarse1,10,span,17,14,0,0.19288419359999998,74,65,keep
fine0,146,1,16,51,1,0.19683972899999996,65,61,keep
fine0,182,1,0,0,2,0.6515565547499997,61,60,keep
coarse0,3,span,21,15,1,-0.13778781029999998,60,59,keep
coarse1,3,span,26,18,0,-0.14466314519999995,59,52,keep
fine0,189,1,1,67,2,0.6756882789999998,52,52,no_gain
fine0,196,1,1,67,2,0.6998200032499998,52,50,keep
fine0,268,span,5,2,1,-0.06561324299999999,50,44,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.
