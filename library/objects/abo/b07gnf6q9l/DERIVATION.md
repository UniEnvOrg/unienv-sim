# ABO B07GNF6Q9L: set of 2 bistro-style dining chairs creates a charming place to sit and visit

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 21 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 28 → 49 (budget 64). Lost through-rays and signed premature hits: 617 → 32. Baseline covered scan area 0.9363686 of 0.9363686 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,2,span,4,4,1,-0.12659359439999995,617,530,keep
coarse0,6,span,5,29,2,0.11061698829999997,530,478,keep
coarse0,16,span,6,31,1,-0.09494519579999997,478,411,keep
coarse0,18,span,7,33,1,-0.03164839859999999,411,370,keep
coarse1,3,span,4,28,0,-0.10934699999999999,370,364,keep
coarse0,21,span,9,35,2,0.2722879711999999,364,330,keep
coarse1,9,span,5,37,2,0.11061698829999997,330,330,no_gain
coarse1,18,span,5,37,2,0.2722879711999999,330,329,keep
coarse1,3,span,10,38,0,-0.10934699999999999,329,291,keep
fine1,0,span,7,30,0,-0.15621,291,272,keep
coarse1,9,span,5,40,0,0.109347,272,252,keep
fine1,5,span,9,45,0,0.10413999999999997,252,178,keep
coarse1,17,span,15,39,0,-0.07289799999999999,178,176,keep
fine1,47,span,14,43,0,0.10413999999999997,176,108,keep
coarse1,18,span,7,41,0,-0.03644899999999998,108,92,keep
fine1,64,0,12,32,0,-0.10414,92,64,keep
fine0,97,1,19,51,1,0.13563599399999995,64,63,keep
fine1,96,span,20,59,0,0.10413999999999997,63,52,keep
depth-y,10304,early,8,55,0,0.0834709923664122,2148,1393,keep
depth-y,11338,early,15,34,0,0.02782366412213738,1046,800,keep
depth-y,11727,early,22,60,0,0.011924427480916044,800,518,keep
depth-y,10579,early,9,63,0,0.13514351145038161,311,219,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: -y early 122.74 cm² (17.201%), -z early 109.24 cm² (6.667%), +y early 100.04 cm² (14.019%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.
