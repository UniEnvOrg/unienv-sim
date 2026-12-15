# ABO B07QS3M9BS: amazonbasics, sedia da ufficio, stile sportivo, con altezza e braccioli regolabili

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 187 → 116. Baseline covered scan area 2.9190236 of 2.9643639 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,4,4,0,-0.10136000419999996,187,184,keep
coarse1,30,span,6,5,0,-0.10136000419999996,184,162,keep
coarse1,32,span,7,51,0,0.0,162,162,no_gain
coarse1,33,span,7,51,0,0.050680002099999955,162,162,no_gain
coarse1,34,span,7,51,0,0.10136000419999996,162,162,no_gain
coarse1,35,span,7,51,0,0.15204000629999997,162,162,no_gain
coarse1,36,span,7,51,0,0.20272000839999998,162,162,no_gain
fine1,123,span,7,51,0,0.07240000299999996,162,162,no_gain
fine1,124,span,7,51,0,0.14480000599999993,162,162,no_gain
fine1,146,span,7,51,0,0.21720000899999994,162,162,no_gain
fine1,156,span,7,51,0,-0.07240000299999998,162,162,no_gain
coarse1,32,span,5,49,0,0.0,162,162,no_gain
coarse1,33,span,5,49,0,0.050680002099999955,162,162,no_gain
coarse1,34,span,5,49,0,0.10136000419999996,162,162,no_gain
coarse1,35,span,5,49,0,0.15204000629999997,162,162,no_gain
coarse1,36,span,5,49,0,0.20272000839999998,162,162,no_gain
fine1,123,span,5,49,0,0.07240000299999996,162,162,no_gain
fine1,124,span,5,49,0,0.14480000599999993,162,162,no_gain
fine1,146,span,5,49,0,0.21720000899999994,162,162,no_gain
fine1,156,span,5,49,0,-0.07240000299999998,162,162,no_gain
fine0,14,span,1,1,1,-0.20190001799999996,162,158,keep
fine0,15,0,2,53,1,-0.134600012,158,154,keep
coarse0,41,span,0,0,1,-0.18844001679999994,154,153,keep
fine0,16,span,4,55,1,-0.067300006,153,151,keep
coarse0,41,span,1,57,1,-0.18844001679999994,151,,degenerate
coarse0,42,span,1,57,1,-0.14133001259999997,151,151,no_gain
coarse0,48,span,1,57,1,0.1413300126,151,151,no_gain
fine0,190,span,1,57,1,-0.134600012,151,151,no_gain
fine0,194,span,1,57,1,0.13460001199999996,151,151,no_gain
fine1,189,0,1,57,2,0.8308998949999998,151,149,keep
coarse0,41,span,20,13,2,0.8546398919999999,149,147,keep
coarse0,42,span,2,61,1,-0.14133001259999997,147,146,keep
fine0,15,1,15,7,1,-0.134600012,146,145,keep
fine0,18,span,7,59,1,0.06730000599999998,145,137,keep
fine0,16,span,17,67,1,-0.067300006,137,132,keep
coarse1,17,span,22,11,0,-0.10136000419999996,132,130,keep
coarse0,48,span,3,65,1,0.1413300126,130,126,keep
coarse1,22,span,24,73,0,0.15204000629999997,126,122,keep
fine0,18,span,19,71,1,0.06730000599999998,122,116,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
