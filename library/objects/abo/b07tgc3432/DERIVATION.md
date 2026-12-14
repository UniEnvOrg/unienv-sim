# ABO B07TGC3432: brown dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 23 → 26 (budget 64). Lost through-rays and signed premature hits: 186 → 14. Baseline covered scan area 1.2341662 of 1.2463044 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,1,1,0,-0.07695610859999999,186,29,keep
fine0,162,1,2,24,1,-0.09490207399999998,29,15,keep
depth+z,8175,early,1,23,1,-2.7755575615628914e-17,990,342,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 154.86 cm² (6.874%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.




## seat-v1/A6 calibration only; 26 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/15 patches, 0 hulls; skipped 31 without a hit and 8 with d>80 mm. Before {'missing': 31, 'short_cells': 28, 'max_short_mm': 455.5098, 'phantom_cells': 3047, 'max_phantom_mm': 91.6951}; after {'missing': 31, 'short_cells': 28, 'max_short_mm': 455.5098, 'phantom_cells': 3047, 'max_phantom_mm': 91.6951}.

- #1 at [39, 90]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #2 at [40, 21]: 2 cells, 0.238 cm³ deficit, no 3x3, 0 hulls.
- #3 at [97, 83]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #4 at [98, 81]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.
- #5 at [99, 79]: 2 cells, 0.248 cm³ deficit, no 3x3, 0 hulls.
- #6 at [100, 78]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #7 at [101, 76]: 1 cells, 0.131 cm³ deficit, no 3x3, 0 hulls.
- #8 at [102, 28]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #9 at [102, 74]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #10 at [103, 72]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #11 at [104, 70]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #12 at [105, 68]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #13 at [106, 63]: 4 cells, 0.410 cm³ deficit, no 3x3, 0 hulls.
- #14 at [107, 61]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #15 at [108, 55]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1751, 'max_short_mm': 24.4612, 'phantom_cells': 664, 'max_phantom_mm': 18.6442}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 7.0742, 'phantom_cells': 664, 'max_phantom_mm': 18.6442}.

- #1 at [9, 124]: 1293 cells, 390.939 cm³ deficit, accepted, 2 hulls.
- #2 at [59, 161]: 51 cells, 10.252 cm³ deficit, accepted, 1 hulls.
- #3 at [64, 130]: 406 cells, 86.270 cm³ deficit, accepted, 1 hulls.
- #4 at [79, 160]: 1 cells, 0.177 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07qvssy5p`. Separate package, not an alias.
