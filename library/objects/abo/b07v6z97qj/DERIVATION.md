# ABO B07V6Z97QJ: amazonbasics modern leathersoft executive chair, 300lbs capacity with oversized seat cushion, ivory

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

58 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 10 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 58 (budget 64). Lost through-rays and signed premature hits: 135 → 39. Baseline covered scan area 3.1013540 of 3.1349519 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,29,span,8,8,1,-0.1564024917,135,135,no_gain
coarse0,30,span,8,8,1,-0.1042683278,135,133,keep
coarse0,29,span,10,9,1,-0.1564024917,133,133,no_gain
coarse0,30,span,10,9,1,-0.1042683278,133,91,keep
coarse0,36,span,0,0,2,0.5825840931,91,78,keep
coarse0,29,span,9,48,2,0.5825840931,78,76,keep
coarse0,29,span,12,50,2,0.5825840931,76,62,keep
fine0,91,0,6,5,1,-0.223432131,62,60,keep
fine0,92,0,7,59,1,-0.148954754,60,54,keep
fine0,15,span,22,15,1,-0.148954754,54,49,keep
fine0,19,span,21,14,1,0.14895475399999997,49,42,keep
fine0,215,span,5,4,2,0.8518918342499999,42,39,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07v2nrp5r`. The render and geometry use this listing’s own scan.
