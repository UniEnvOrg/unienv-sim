# ABO B07HZ6SBM5: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 36 → 13. Baseline covered scan area 5.4534023 of 5.4534023 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,77,span,5,5,2,0.3242514239999999,36,34,keep
fine1,77,0,7,6,2,0.3242514239999999,34,30,keep
fine0,35,1,21,19,1,-0.22859719799999995,30,22,keep
fine0,36,1,22,53,1,-0.15239813199999996,22,22,no_gain
fine0,37,1,22,53,1,-0.07619906599999998,22,21,keep
fine0,38,1,23,55,1,0.0,21,21,no_gain
fine0,39,1,23,55,1,0.07619906599999997,21,21,no_gain
fine0,40,1,23,55,1,0.15239813199999994,21,21,no_gain
fine0,41,1,23,55,1,0.22859719799999995,21,21,no_gain
fine1,91,0,8,51,2,0.3782933279999999,21,19,keep
fine1,91,0,6,49,2,0.3782933279999999,19,15,keep
fine0,35,1,26,20,1,-0.22859719799999995,15,14,keep
fine1,152,span,30,23,0,0.20272341999999993,14,14,no_gain
fine1,152,span,32,25,0,0.20272341999999993,14,14,no_gain
fine0,36,1,27,61,1,-0.15239813199999996,14,13,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 56 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/6 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 11406, 'max_short_mm': 32.6904, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 10068, 'max_short_mm': 32.6904, 'phantom_cells': 0, 'max_phantom_mm': 0.1182}.

- #1 at [72, 23]: 84 cells, 41.027 cm³ deficit, no 3x3, 0 hulls.
- #2 at [72, 91]: 53 cells, 31.130 cm³ deficit, no 3x3, 0 hulls.
- #3 at [76, 119]: 9 cells, 3.672 cm³ deficit, no 3x3, 0 hulls.
- #4 at [76, 127]: 1 cells, 0.395 cm³ deficit, no 3x3, 0 hulls.
- #5 at [80, 12]: 9919 cells, 2544.264 cm³ deficit, no feasible cut, 0 hulls.
- #6 at [144, 32]: 1340 cells, 214.673 cm³ deficit, accepted, 1 hulls.
back: 3/5 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5554, 'max_short_mm': 40.7503, 'phantom_cells': 1148, 'max_phantom_mm': 34.4811}; after {'missing': 0, 'short_cells': 6, 'max_short_mm': 10.4133, 'phantom_cells': 1148, 'max_phantom_mm': 34.4811}.

- #1 at [13, 112]: 1996 cells, 345.657 cm³ deficit, accepted, 1 hulls.
- #2 at [14, 168]: 3429 cells, 917.745 cm³ deficit, accepted, 5 hulls.
- #3 at [24, 149]: 122 cells, 16.369 cm³ deficit, accepted, 1 hulls.
- #4 at [82, 209]: 2 cells, 0.228 cm³ deficit, no 3x3, 0 hulls.
- #5 at [89, 211]: 5 cells, 1.416 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 13 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
