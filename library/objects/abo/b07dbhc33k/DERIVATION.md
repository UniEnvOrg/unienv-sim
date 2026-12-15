# ABO B07DBHC33K: amazon brand – ravenna home wood and metal detailed swivel kitchen bar stool, height, dark espresso

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 196 → 49. Baseline covered scan area 1.1408516 of 1.1446221 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,45,span,1,1,2,0.8139359375999999,196,154,keep
coarse1,40,span,3,2,2,0.8139359375999999,154,123,keep
fine1,209,0,2,49,0,0.134281995,123,103,keep
coarse0,13,span,0,0,2,0.3617493056,103,102,keep
coarse1,36,span,1,55,2,0.5991472874,102,87,keep
fine1,225,0,12,7,0,-0.08952133000000001,87,84,keep
fine1,210,1,7,51,2,0.8761115995,84,81,keep
coarse1,43,span,15,8,0,-0.06266493100000001,81,76,keep
fine1,229,0,10,4,0,0.08952132999999998,76,70,keep
fine1,224,0,8,61,0,-0.134281995,70,64,keep
fine1,235,span,16,59,0,0.04476066499999999,64,61,keep
fine1,199,0,20,9,0,0.0,61,59,keep
fine0,174,0,6,50,2,0.7065416125,59,58,keep
fine0,181,span,3,48,2,0.734803277,58,56,keep
fine0,181,span,8,73,2,0.734803277,56,52,keep
fine0,131,1,59,44,2,0.5369716255,52,49,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07dbcfm4r`. The render and geometry use this listing’s own scan.
