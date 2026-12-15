# ABO B07GPF4GDL: counter-height stool for indoor or outdoor use; ideal for a shop, kitchen, game room, or patio

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 23 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 415 → 138. Baseline covered scan area 0.8271673 of 0.8272552 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,38,span,6,6,2,0.3230879735,415,357,keep
coarse1,26,span,5,5,2,0.3230879735,357,320,keep
coarse1,38,span,4,4,2,0.3230879735,320,255,keep
coarse0,26,span,10,7,2,0.3230879735,255,232,keep
fine1,194,1,42,38,2,0.426719965,232,227,keep
fine1,194,0,48,43,2,0.426719965,227,220,keep
fine0,190,0,47,42,2,0.426719965,220,216,keep
fine0,190,0,45,40,2,0.426719965,216,210,keep
fine0,204,0,49,61,2,0.4571999625,210,208,keep
fine0,204,0,46,63,2,0.4571999625,208,204,keep
fine1,208,0,53,59,2,0.4571999625,204,202,keep
fine1,208,0,43,57,2,0.4571999625,202,198,keep
fine1,91,0,10,54,2,0.2133599825,198,188,keep
fine1,91,0,8,48,2,0.2133599825,188,168,keep
fine0,96,0,6,50,2,0.2133599825,168,158,keep
fine0,96,0,4,52,2,0.2133599825,158,138,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07gncvksg`. The render and geometry use this listing’s own scan.
