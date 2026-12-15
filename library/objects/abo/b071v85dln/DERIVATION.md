# ABO B071V85DLN: amazonbasics outdoor zero gravity lounge folding chair, burgundy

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

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 241 → 59. Baseline covered scan area 3.0440742 of 3.1059377 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,0,0,1,-0.2952746622,241,225,keep
coarse0,3,span,1,49,1,-0.1476373311,225,219,keep
coarse0,6,span,2,51,2,0.14645916609999995,219,210,keep
coarse0,7,span,50,47,2,0.14645916609999995,210,195,keep
coarse0,1,span,9,6,2,0.14645916609999995,195,169,keep
coarse0,0,span,50,46,2,0.14645916609999995,169,146,keep
coarse0,8,span,11,7,2,0.14645916609999995,146,121,keep
coarse1,17,span,5,2,0,-0.12391089199999997,121,99,keep
fine0,2,span,2,52,1,-0.070303491,99,95,keep
fine0,3,span,55,54,1,0.0,95,95,no_gain
fine0,4,span,55,54,1,0.07030349099999998,95,95,no_gain
fine0,5,span,55,54,1,0.14060698199999996,95,95,no_gain
fine0,13,span,55,54,1,0.210910473,95,95,no_gain
fine0,3,span,3,65,1,0.0,95,95,no_gain
fine0,4,span,3,65,1,0.07030349099999998,95,95,no_gain
fine0,5,span,3,65,1,0.14060698199999996,95,95,no_gain
fine0,6,1,3,65,1,0.210910473,95,94,keep
fine0,70,0,17,9,1,-0.210910473,94,88,keep
fine0,1,span,55,58,1,-0.140606982,88,79,keep
coarse1,23,span,11,5,0,0.24782178399999993,79,72,keep
fine0,21,span,13,56,1,-0.210910473,72,63,keep
coarse1,17,span,20,69,0,-0.12391089199999997,63,62,keep
fine0,26,span,16,60,1,0.14060698199999996,62,59,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b071173fs8`. The render and geometry use this listing’s own scan.
