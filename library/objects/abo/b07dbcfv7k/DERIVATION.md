# ABO B07DBCFV7K: amazon brand – ravenna home wood and metal detailed swivel kitchen bar stool, height, dark espresso

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 105 → 47. Baseline covered scan area 1.1924429 of 1.1963412 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,191,0,4,4,2,0.7818032739999999,105,97,keep
fine1,193,0,3,3,2,0.7818032739999999,97,95,keep
fine0,181,0,8,6,2,0.725960183,95,93,keep
fine1,207,0,4,51,2,0.837646365,93,91,keep
fine0,181,1,12,8,2,0.725960183,91,87,keep
fine0,188,span,10,53,2,0.7538817284999999,87,83,keep
fine1,214,0,5,55,2,0.8655679104999999,83,81,keep
fine0,188,span,15,57,2,0.7538817284999999,81,76,keep
fine1,235,span,6,61,2,0.949332547,76,74,keep
fine1,236,0,10,5,2,0.949332547,74,72,keep
coarse0,22,span,2,2,2,0.35739578240000003,72,66,keep
coarse0,22,span,0,0,2,0.35739578240000003,66,58,keep
fine1,233,0,11,49,2,0.949332547,58,54,keep
fine1,235,0,9,65,2,0.949332547,54,,degenerate
fine1,242,0,9,65,2,0.9772540925,54,54,no_gain
fine1,256,0,9,65,2,1.0330971835,54,54,no_gain
fine1,251,0,14,67,2,1.0051756379999999,54,52,keep
fine1,190,span,18,59,0,-0.08666358000000002,52,49,keep
fine1,257,0,15,75,0,0.08666357999999999,49,49,no_gain
fine1,258,0,15,75,0,0.12999537,49,49,no_gain
fine1,252,0,25,10,2,1.0330971835,49,47,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07dbcfm4r`. The render and geometry use this listing’s own scan.
