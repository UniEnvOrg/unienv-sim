# ABO B08568YKWY: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

28 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 23 → 28 (budget 64). Lost through-rays and signed premature hits: 138 → 4. Baseline covered scan area 1.7821238 of 1.7821238 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,2,span,9,9,0,-0.17746461599999996,138,45,keep
fine1,0,span,22,21,0,-0.19014065999999996,45,27,keep
fine1,0,span,9,23,2,0.023238669249999996,27,6,keep
depth-y,4746,early,8,8,2,0.1176893979184549,1618,1085,keep
depth+y,4746,early,7,7,2,0.1176893979184549,812,277,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -y early 128.18 cm² (8.387%), +y early 128.18 cm² (8.387%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 28 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 9/18 patches, 9 hulls; skipped 150 without a hit and 0 with d>80 mm. Before {'missing': 150, 'short_cells': 2305, 'max_short_mm': 69.5479, 'phantom_cells': 0, 'max_phantom_mm': 1.9083}; after {'missing': 150, 'short_cells': 137, 'max_short_mm': 12.8144, 'phantom_cells': 0, 'max_phantom_mm': 2.5757}.

- #1 at [34, 1]: 98 cells, 34.554 cm³ deficit, accepted, 1 hulls.
- #2 at [34, 95]: 428 cells, 108.007 cm³ deficit, accepted, 1 hulls.
- #3 at [38, 7]: 3 cells, 0.490 cm³ deficit, no 3x3, 0 hulls.
- #4 at [39, 10]: 5 cells, 0.788 cm³ deficit, no 3x3, 0 hulls.
- #5 at [39, 88]: 7 cells, 1.092 cm³ deficit, no 3x3, 0 hulls.
- #6 at [40, 15]: 2 cells, 0.213 cm³ deficit, no 3x3, 0 hulls.
- #7 at [40, 30]: 83 cells, 13.997 cm³ deficit, no 3x3, 0 hulls.
- #8 at [53, 36]: 487 cells, 57.617 cm³ deficit, accepted, 1 hulls.
- #9 at [58, 4]: 10 cells, 1.038 cm³ deficit, no 3x3, 0 hulls.
- #10 at [60, 0]: 5 cells, 1.127 cm³ deficit, no 3x3, 0 hulls.
- #11 at [70, 39]: 379 cells, 41.936 cm³ deficit, accepted, 1 hulls.
- #12 at [75, 4]: 14 cells, 1.474 cm³ deficit, no 3x3, 0 hulls.
- #13 at [83, 0]: 152 cells, 30.959 cm³ deficit, accepted, 1 hulls.
- #14 at [91, 14]: 198 cells, 22.454 cm³ deficit, accepted, 1 hulls.
- #15 at [92, 94]: 27 cells, 2.837 cm³ deficit, accepted, 1 hulls.
- #16 at [94, 88]: 25 cells, 2.560 cm³ deficit, accepted, 1 hulls.
- #17 at [95, 61]: 8 cells, 0.802 cm³ deficit, no 3x3, 0 hulls.
- #18 at [120, 14]: 374 cells, 109.588 cm³ deficit, accepted, 1 hulls.
back: 7/9 patches, 7 hulls; skipped 8 without a hit and 0 with d>80 mm. Before {'missing': 8, 'short_cells': 4134, 'max_short_mm': 17.9941, 'phantom_cells': 0, 'max_phantom_mm': 3.2245}; after {'missing': 8, 'short_cells': 19, 'max_short_mm': 17.9453, 'phantom_cells': 0, 'max_phantom_mm': 3.3423}.

- #1 at [1, 106]: 37 cells, 5.007 cm³ deficit, accepted, 1 hulls.
- #2 at [1, 138]: 37 cells, 5.358 cm³ deficit, accepted, 1 hulls.
- #3 at [2, 123]: 27 cells, 3.389 cm³ deficit, accepted, 1 hulls.
- #4 at [2, 154]: 48 cells, 5.762 cm³ deficit, accepted, 1 hulls.
- #5 at [2, 170]: 11 cells, 3.280 cm³ deficit, no 3x3, 0 hulls.
- #6 at [6, 144]: 8 cells, 0.814 cm³ deficit, no 3x3, 0 hulls.
- #7 at [6, 122]: 3889 cells, 687.043 cm³ deficit, accepted, 1 hulls.
- #8 at [98, 121]: 46 cells, 6.218 cm³ deficit, accepted, 1 hulls.
- #9 at [99, 106]: 31 cells, 3.791 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 4 residual horizontal events. Final proxy: 44 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
