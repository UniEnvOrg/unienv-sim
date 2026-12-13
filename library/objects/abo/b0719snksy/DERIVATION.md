# ABO B0719SNKSY: amazon brand – rivet west, mid-century, oak platform bed with inlays, queen, dark oak finish

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

41 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 38 → 41 (budget 64). Lost through-rays and signed premature hits: 25 → 17. Baseline covered scan area 25.6524882 of 25.6524882 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,98,1,0,0,1,-0.666248706,25,25,no_gain
fine0,99,0,0,0,1,-0.44416580400000005,25,24,keep
fine1,34,1,36,35,2,0.14614667,24,20,keep
depth+y,27358,early,37,41,2,0.2693488116040956,3386,,degenerate
depth+y,27759,early,37,41,2,0.2733391643686007,3386,,degenerate
depth+y,26958,early,37,41,2,0.26535845883959047,3386,,degenerate
depth+y,28160,early,37,41,2,0.27732951713310583,3386,,degenerate
depth+y,26557,early,37,41,2,0.26136810607508537,3386,1289,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.

Original proxy regions exceeding the depth limits: +y early 536.23 cm² (2.844%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.
