# ABO B082QBH69W: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

42 bounded convex pieces. Connected components subdivided by 19 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 34 → 42 (budget 64). Lost through-rays and signed premature hits: 251 → 23. Baseline covered scan area 3.2977722 of 3.2977722 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,3,3,0,-0.11023599299999998,251,108,keep
fine0,98,1,4,35,1,-0.2285878229999999,108,91,keep
fine0,104,1,5,37,1,0.2285878229999999,91,76,keep
fine1,184,1,24,21,0,-0.078739995,76,59,keep
fine1,184,0,22,19,0,-0.078739995,59,33,keep
fine0,147,1,5,38,1,-0.2285878229999999,33,,degenerate
fine0,155,1,5,38,1,-0.15239188199999998,33,27,keep
fine0,153,1,3,34,1,0.2285878229999999,27,27,no_gain
fine0,211,1,3,34,1,-0.15239188199999998,27,25,keep
depth+z,22112,early,4,47,1,0.06781837680628267,2667,1733,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 421.27 cm² (7.325%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 42 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/4 patches, 2 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 4107, 'max_short_mm': 26.682, 'phantom_cells': 2550, 'max_phantom_mm': 117.7751}; after {'missing': 4, 'short_cells': 12, 'max_short_mm': 20.3564, 'phantom_cells': 2550, 'max_phantom_mm': 117.7751}.

- #1 at [56, 82]: 11 cells, 3.657 cm³ deficit, no 3x3, 0 hulls.
- #2 at [70, 45]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #3 at [74, 67]: 1557 cells, 251.756 cm³ deficit, accepted, 1 hulls.
- #4 at [80, 23]: 2538 cells, 436.242 cm³ deficit, accepted, 1 hulls.
back: 2/2 patches, 2 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 1966, 'max_short_mm': 62.9646, 'phantom_cells': 3271, 'max_phantom_mm': 48.9662}; after {'missing': 2, 'short_cells': 1, 'max_short_mm': 62.9646, 'phantom_cells': 3271, 'max_phantom_mm': 48.9662}.

- #1 at [16, 139]: 1924 cells, 612.555 cm³ deficit, accepted, 1 hulls.
- #2 at [90, 106]: 42 cells, 6.279 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 23 residual horizontal events. Final proxy: 46 convex pieces. No motion or articulation claimed.
