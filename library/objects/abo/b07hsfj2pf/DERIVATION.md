# ABO B07HSFJ2PF: amazon brand – rivet modern barstool, set of 2, black and oak

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 43 → 55 (budget 64). Lost through-rays and signed premature hits: 321 → 6. Baseline covered scan area 0.5913408 of 0.5913408 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,0,1,38,38,2,0.020295968750000004,321,203,keep
fine0,5,0,34,34,2,0.020295968750000004,203,127,keep
fine0,5,1,1,1,2,0.020295968750000004,127,42,keep
fine0,0,0,39,37,1,-0.156272022,42,28,keep
fine0,224,0,0,0,1,-0.156272022,28,19,keep
fine1,269,0,39,36,0,0.0,19,16,keep
fine1,224,0,47,41,0,-0.16387097399999997,16,12,keep
depth-x,8496,early,37,46,2,0.25794876539408873,1744,1426,keep
depth+x,7319,early,3,48,2,0.221955914408867,1342,1044,keep
depth-x,2099,early,43,49,2,0.06598689347290641,910,630,keep
depth+x,7343,early,47,44,2,0.22595512007389162,509,279,keep
depth-x,3396,early,38,57,2,0.10197974445812807,164,53,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: -x early 80.78 cm² (20.095%), +x early 76.01 cm² (18.908%), -x early 63.77 cm² (15.862%), +x early 54.86 cm² (13.647%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

0.2.0: Reduce the overshoot of the slender stool rails.
