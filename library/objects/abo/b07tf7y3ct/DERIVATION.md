# ABO B07TF7Y3CT: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 27 → 30 (budget 64). Lost through-rays and signed premature hits: 187 → 16. Baseline covered scan area 1.2233116 of 1.2354498 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,0,0,0,-0.07699999719999998,187,31,keep
fine0,162,1,1,28,1,-0.095199998,31,16,keep
depth+z,8176,early,0,27,1,2.7755575615628914e-17,964,338,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 151.13 cm² (6.702%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 30 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/20 patches, 2 hulls; skipped 24 without a hit and 4 with d>80 mm. Before {'missing': 24, 'short_cells': 139, 'max_short_mm': 458.8524, 'phantom_cells': 3709, 'max_phantom_mm': 91.7063}; after {'missing': 24, 'short_cells': 34, 'max_short_mm': 458.8524, 'phantom_cells': 3709, 'max_phantom_mm': 91.7063}.

- #1 at [39, 5]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
- #2 at [39, 27]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #3 at [39, 89]: 2 cells, 0.369 cm³ deficit, no 3x3, 0 hulls.
- #4 at [40, 21]: 10 cells, 1.109 cm³ deficit, no 3x3, 0 hulls.
- #5 at [88, 89]: 1 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #6 at [90, 88]: 2 cells, 0.581 cm³ deficit, no 3x3, 0 hulls.
- #7 at [92, 7]: 1 cells, 0.163 cm³ deficit, no 3x3, 0 hulls.
- #8 at [93, 8]: 1 cells, 0.213 cm³ deficit, no 3x3, 0 hulls.
- #9 at [93, 87]: 1 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.
- #10 at [94, 9]: 1 cells, 0.229 cm³ deficit, no 3x3, 0 hulls.
- #11 at [95, 10]: 1 cells, 0.229 cm³ deficit, no 3x3, 0 hulls.
- #12 at [96, 11]: 1 cells, 0.221 cm³ deficit, no 3x3, 0 hulls.
- #13 at [96, 39]: 105 cells, 20.773 cm³ deficit, accepted, 2 hulls.
- #14 at [97, 12]: 1 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #15 at [98, 13]: 1 cells, 0.198 cm³ deficit, no 3x3, 0 hulls.
- #16 at [99, 14]: 1 cells, 0.171 cm³ deficit, no 3x3, 0 hulls.
- #17 at [100, 15]: 1 cells, 0.160 cm³ deficit, no 3x3, 0 hulls.
- #18 at [101, 16]: 1 cells, 0.153 cm³ deficit, no 3x3, 0 hulls.
- #19 at [102, 17]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
- #20 at [102, 28]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
back: 3/3 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1763, 'max_short_mm': 24.2847, 'phantom_cells': 611, 'max_phantom_mm': 17.7817}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9971, 'phantom_cells': 611, 'max_phantom_mm': 17.7817}.

- #1 at [9, 123]: 1309 cells, 395.394 cm³ deficit, accepted, 2 hulls.
- #2 at [59, 160]: 54 cells, 10.941 cm³ deficit, accepted, 1 hulls.
- #3 at [65, 131]: 400 cells, 84.045 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 16 residual horizontal events. Final proxy: 36 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
