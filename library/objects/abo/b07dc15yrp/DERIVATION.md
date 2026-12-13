# ABO B07DC15YRP: umi gaming chair office chair with footrests gamer swivel chair height-adjustable gaming chair pc chair ergonomic executive chair with armrests

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 106 → 54. Baseline covered scan area 3.4168190 of 3.4966994 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,5,span,1,1,1,-0.04899999860000001,106,92,keep
fine0,17,0,2,49,1,0.0,92,93,no_gain
fine0,18,span,2,49,1,0.06999999799999997,92,81,keep
fine0,197,span,4,2,2,0.9279999709999999,81,81,no_gain
fine0,204,span,4,2,2,0.9599999699999999,81,81,no_gain
fine0,211,span,4,2,2,0.9919999689999998,81,72,keep
fine0,14,0,1,48,1,-0.20999999399999994,72,71,keep
fine0,201,1,50,46,1,0.13999999599999993,71,70,keep
fine0,201,0,52,47,1,0.13999999599999993,70,69,keep
fine0,17,0,3,50,1,0.0,69,68,keep
fine0,213,span,53,58,2,0.9919999689999998,68,68,no_gain
fine0,220,span,53,58,2,1.0239999679999998,68,68,no_gain
fine0,20,0,5,51,1,0.20999999399999994,68,68,no_gain
fine1,15,1,5,51,0,-0.139999996,68,67,keep
fine0,14,0,2,55,1,-0.20999999399999994,67,,degenerate
fine0,15,1,2,55,1,-0.139999996,67,67,no_gain
fine0,16,span,2,55,1,-0.069999998,67,64,keep
fine0,213,span,53,56,2,0.9919999689999998,64,64,no_gain
fine0,220,span,53,56,2,1.0239999679999998,64,64,no_gain
fine1,135,0,11,4,0,-0.069999998,64,63,keep
fine1,135,1,13,5,0,-0.069999998,63,56,keep
depth-z,6193,early,2,64,0,-0.07599999782857142,2707,1605,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: -z early 424.16 cm² (10.049%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.
