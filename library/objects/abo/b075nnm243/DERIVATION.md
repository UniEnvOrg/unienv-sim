# ABO B075NNM243: marchio amazon - movian dyvran - divano angolare a 3 posti, blu polvere

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

43 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

The listing describes sectional seating. The complete scan used here shows one straight sofa, with no additional section or separate chaise.

## Guided split log

Bounded convex hulls: 31 → 43 (budget 64). Lost through-rays and signed premature hits: 92 → 9. Baseline covered scan area 8.4850562 of 8.4850562 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,42,span,13,13,2,0.5987119679999998,92,44,keep
fine0,161,1,13,31,1,-0.5924110829999999,44,30,keep
fine0,163,1,14,34,1,-0.19747036099999998,30,22,keep
fine0,165,1,15,36,1,0.19747036099999993,22,15,keep
depth+z,81081,early,16,38,1,0.5944680659270835,9220,6091,keep
depth+z,89309,early,17,40,1,0.7549127342395833,4825,4243,keep
depth+z,11871,early,13,33,1,-0.7549127342395832,4243,3628,keep
depth+z,71166,early,17,39,1,0.4011116707812502,3633,3615,keep
depth+z,11446,early,21,32,1,-0.7631406659479165,3615,3493,keep
depth+z,30232,early,15,35,1,-0.3969977049270832,3308,3298,keep
depth+z,50278,early,17,37,1,-0.0061709487812499075,3298,3273,keep
depth+z,89529,early,22,42,0,-0.15942203412322276,3273,2946,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: +z early 997.89 cm² (6.157%), +x early 512.98 cm² (3.920%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

0.2.0: Reduce the oversized ridge between seat and backrest.
