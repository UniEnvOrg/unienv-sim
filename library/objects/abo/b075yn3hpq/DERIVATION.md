# ABO B075YN3HPQ: taupe dining chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 229 → 7. Baseline covered scan area 1.0603674 of 1.0603674 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,25,span,14,14,2,0.27444337919999995,229,191,keep
fine1,0,0,17,16,2,0.021440888999999994,191,54,keep
fine1,0,1,14,48,0,-0.15539809799999996,54,54,no_gain
fine1,1,1,14,48,0,-0.10359873199999999,54,17,keep
fine1,0,1,14,52,2,0.021440888999999994,17,,degenerate
fine1,7,1,14,52,2,0.04288177799999999,17,,degenerate
fine1,14,1,14,52,2,0.06432266699999997,17,11,keep
depth+y,5048,early,8,8,2,0.15357660027906972,2649,1910,keep
depth-y,5048,early,11,10,2,0.15357660027906972,1666,939,keep
depth+y,2062,early,8,56,2,0.061829540372093005,702,466,keep
depth-y,2062,early,12,58,2,0.061829540372093005,354,119,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +y early 210.28 cm² (34.037%), -y early 209.01 cm² (33.831%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
