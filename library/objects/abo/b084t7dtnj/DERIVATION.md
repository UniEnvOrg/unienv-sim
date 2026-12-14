# ABO B084T7DTNJ: grey dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 27 → 30 (budget 64). Lost through-rays and signed premature hits: 187 → 16. Baseline covered scan area 1.2508087 of 1.2632036 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,1,1,0,-0.07699999719999998,187,31,keep
fine0,162,1,2,28,1,-0.09669799599999998,31,16,keep
depth+z,8314,early,1,27,1,0.0,989,332,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 154.95 cm² (6.760%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.




## seat-v1/A6 calibration only; 30 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/19 patches, 2 hulls; skipped 28 without a hit and 4 with d>80 mm. Before {'missing': 28, 'short_cells': 145, 'max_short_mm': 467.3484, 'phantom_cells': 3793, 'max_phantom_mm': 90.0844}; after {'missing': 28, 'short_cells': 39, 'max_short_mm': 467.3484, 'phantom_cells': 3793, 'max_phantom_mm': 90.0844}.

- #1 at [38, 91]: 5 cells, 1.302 cm³ deficit, no 3x3, 0 hulls.
- #2 at [39, 5]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #3 at [39, 27]: 2 cells, 0.216 cm³ deficit, no 3x3, 0 hulls.
- #4 at [40, 21]: 12 cells, 1.307 cm³ deficit, no 3x3, 0 hulls.
- #5 at [89, 90]: 1 cells, 0.225 cm³ deficit, no 3x3, 0 hulls.
- #6 at [91, 89]: 2 cells, 0.602 cm³ deficit, no 3x3, 0 hulls.
- #7 at [92, 7]: 1 cells, 0.182 cm³ deficit, no 3x3, 0 hulls.
- #8 at [93, 8]: 1 cells, 0.241 cm³ deficit, no 3x3, 0 hulls.
- #9 at [94, 9]: 1 cells, 0.262 cm³ deficit, no 3x3, 0 hulls.
- #10 at [95, 10]: 1 cells, 0.268 cm³ deficit, no 3x3, 0 hulls.
- #11 at [96, 11]: 1 cells, 0.269 cm³ deficit, no 3x3, 0 hulls.
- #12 at [96, 39]: 106 cells, 20.958 cm³ deficit, accepted, 2 hulls.
- #13 at [97, 12]: 1 cells, 0.280 cm³ deficit, no 3x3, 0 hulls.
- #14 at [98, 13]: 1 cells, 0.303 cm³ deficit, no 3x3, 0 hulls.
- #15 at [99, 14]: 1 cells, 0.309 cm³ deficit, no 3x3, 0 hulls.
- #16 at [100, 15]: 1 cells, 0.315 cm³ deficit, no 3x3, 0 hulls.
- #17 at [101, 16]: 1 cells, 0.319 cm³ deficit, no 3x3, 0 hulls.
- #18 at [102, 17]: 1 cells, 0.312 cm³ deficit, no 3x3, 0 hulls.
- #19 at [102, 28]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 4 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 1833, 'max_short_mm': 24.3453, 'phantom_cells': 611, 'max_phantom_mm': 16.6042}; after {'missing': 1, 'short_cells': 1, 'max_short_mm': 4.6551, 'phantom_cells': 611, 'max_phantom_mm': 16.6042}.

- #1 at [9, 125]: 1339 cells, 402.146 cm³ deficit, accepted, 2 hulls.
- #2 at [60, 163]: 58 cells, 11.237 cm³ deficit, accepted, 1 hulls.
- #3 at [65, 132]: 435 cells, 96.973 cm³ deficit, accepted, 1 hulls.
- #4 at [86, 132]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07qvssy5p`. Separate package, not an alias.
