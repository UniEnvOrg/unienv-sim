# ABO B07TD47Y74: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 27 → 30 (budget 64). Lost through-rays and signed premature hits: 187 → 16. Baseline covered scan area 1.2469939 of 1.2593461 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,1,1,0,-0.07663433819999999,187,31,keep
fine0,162,1,2,28,1,-0.09669713399999998,31,16,keep
depth+z,8253,early,1,27,1,-2.7755575615628914e-17,936,325,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 146.88 cm² (6.439%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 30 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/9 patches, 3 hulls; skipped 20 without a hit and 4 with d>80 mm. Before {'missing': 20, 'short_cells': 147, 'max_short_mm': 467.1473, 'phantom_cells': 3798, 'max_phantom_mm': 87.6254}; after {'missing': 20, 'short_cells': 26, 'max_short_mm': 467.1473, 'phantom_cells': 3798, 'max_phantom_mm': 87.6254}.

- #1 at [38, 91]: 2 cells, 0.436 cm³ deficit, no 3x3, 0 hulls.
- #2 at [39, 21]: 19 cells, 2.130 cm³ deficit, accepted, 1 hulls.
- #3 at [86, 91]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #4 at [88, 90]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #5 at [91, 89]: 1 cells, 0.224 cm³ deficit, no 3x3, 0 hulls.
- #6 at [92, 7]: 15 cells, 4.979 cm³ deficit, no 3x3, 0 hulls.
- #7 at [93, 88]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #8 at [95, 40]: 102 cells, 21.324 cm³ deficit, accepted, 2 hulls.
- #9 at [100, 15]: 1 cells, 0.618 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 4 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 1834, 'max_short_mm': 24.2298, 'phantom_cells': 618, 'max_phantom_mm': 16.5253}; after {'missing': 1, 'short_cells': 1, 'max_short_mm': 4.6292, 'phantom_cells': 618, 'max_phantom_mm': 16.5253}.

- #1 at [9, 126]: 1338 cells, 400.224 cm³ deficit, accepted, 2 hulls.
- #2 at [60, 163]: 58 cells, 11.184 cm³ deficit, accepted, 1 hulls.
- #3 at [65, 131]: 437 cells, 96.891 cm³ deficit, accepted, 1 hulls.
- #4 at [86, 132]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 16 residual horizontal events. Final proxy: 37 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
