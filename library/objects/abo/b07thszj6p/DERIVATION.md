# ABO B07THSZJ6P: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 17 → 11. Baseline covered scan area 1.4731824 of 1.4741306 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth+z,6378,early,2,2,1,-0.05764343668032787,1105,975,keep
depth+z,12453,early,1,1,1,0.11727457807377048,947,922,keep
depth+z,10111,early,1,50,0,-0.12554348282608693,924,755,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 172.38 cm² (7.580%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 51 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/22 patches, 0 hulls; skipped 17 without a hit and 5 with d>80 mm. Before {'missing': 17, 'short_cells': 69, 'max_short_mm': 377.6695, 'phantom_cells': 2149, 'max_phantom_mm': 115.4209}; after {'missing': 17, 'short_cells': 69, 'max_short_mm': 377.6695, 'phantom_cells': 2149, 'max_phantom_mm': 115.4209}.

- #1 at [29, 58]: 2 cells, 0.232 cm³ deficit, no 3x3, 0 hulls.
- #2 at [30, 60]: 8 cells, 0.991 cm³ deficit, no 3x3, 0 hulls.
- #3 at [33, 71]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #4 at [43, 83]: 1 cells, 0.193 cm³ deficit, no 3x3, 0 hulls.
- #5 at [44, 10]: 14 cells, 2.961 cm³ deficit, no 3x3, 0 hulls.
- #6 at [86, 82]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #7 at [88, 81]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #8 at [89, 80]: 2 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #9 at [91, 79]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #10 at [92, 7]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #11 at [92, 78]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #12 at [93, 8]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #13 at [96, 84]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #14 at [97, 83]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #15 at [98, 71]: 19 cells, 2.868 cm³ deficit, no 3x3, 0 hulls.
- #16 at [99, 23]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #17 at [100, 24]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #18 at [104, 61]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #19 at [105, 58]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #20 at [105, 69]: 2 cells, 0.251 cm³ deficit, no 3x3, 0 hulls.
- #21 at [109, 45]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #22 at [109, 53]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
back: 0/0 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.1033, 'phantom_cells': 2088, 'max_phantom_mm': 40.1067}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.1033, 'phantom_cells': 2088, 'max_phantom_mm': 40.1067}.



## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 11 residual horizontal events. Final proxy: 51 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
