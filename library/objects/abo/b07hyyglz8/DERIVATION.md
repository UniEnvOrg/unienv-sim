# ABO B07HYYGLZ8: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

53 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 53 (budget 64). Lost through-rays and signed premature hits: 24 → 9. Baseline covered scan area 5.4888480 of 5.4888480 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,27,span,6,6,2,0.5735959131999999,24,23,keep
fine1,77,0,9,8,2,0.324676932,23,19,keep
fine1,77,0,6,48,2,0.324676932,19,13,keep
fine1,134,1,33,30,0,-0.20644911399999996,13,11,keep
fine1,134,0,36,32,0,-0.20644911399999996,11,9,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 53 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/11 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 11252, 'max_short_mm': 36.9514, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 9907, 'max_short_mm': 36.9514, 'phantom_cells': 0, 'max_phantom_mm': 0.0853}.

- #1 at [77, 124]: 1 cells, 0.428 cm³ deficit, no 3x3, 0 hulls.
- #2 at [78, 27]: 2 cells, 0.910 cm³ deficit, no 3x3, 0 hulls.
- #3 at [78, 120]: 1 cells, 0.521 cm³ deficit, no 3x3, 0 hulls.
- #4 at [79, 31]: 3 cells, 1.653 cm³ deficit, no 3x3, 0 hulls.
- #5 at [79, 116]: 1 cells, 0.632 cm³ deficit, no 3x3, 0 hulls.
- #6 at [80, 36]: 3 cells, 1.846 cm³ deficit, no 3x3, 0 hulls.
- #7 at [80, 111]: 3 cells, 2.185 cm³ deficit, no 3x3, 0 hulls.
- #8 at [81, 42]: 2 cells, 1.418 cm³ deficit, no 3x3, 0 hulls.
- #9 at [81, 106]: 1 cells, 0.830 cm³ deficit, no 3x3, 0 hulls.
- #10 at [84, 12]: 9888 cells, 2527.352 cm³ deficit, no feasible cut, 0 hulls.
- #11 at [147, 32]: 1347 cells, 215.377 cm³ deficit, accepted, 1 hulls.
back: 8/10 patches, 9 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5365, 'max_short_mm': 52.4193, 'phantom_cells': 323, 'max_phantom_mm': 20.5391}; after {'missing': 0, 'short_cells': 25, 'max_short_mm': 5.9041, 'phantom_cells': 323, 'max_phantom_mm': 20.5391}.

- #1 at [13, 112]: 2343 cells, 480.218 cm³ deficit, accepted, 1 hulls.
- #2 at [13, 195]: 1851 cells, 481.328 cm³ deficit, accepted, 2 hulls.
- #3 at [15, 168]: 134 cells, 18.914 cm³ deficit, accepted, 1 hulls.
- #4 at [16, 142]: 12 cells, 1.466 cm³ deficit, no 3x3, 0 hulls.
- #5 at [24, 156]: 31 cells, 4.135 cm³ deficit, accepted, 1 hulls.
- #6 at [31, 170]: 360 cells, 43.539 cm³ deficit, accepted, 1 hulls.
- #7 at [46, 168]: 96 cells, 10.795 cm³ deficit, accepted, 1 hulls.
- #8 at [73, 184]: 13 cells, 1.320 cm³ deficit, no 3x3, 0 hulls.
- #9 at [89, 180]: 39 cells, 4.135 cm³ deficit, accepted, 1 hulls.
- #10 at [109, 169]: 486 cells, 73.878 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: unsplittable, 9 residual horizontal events. Final proxy: 63 convex pieces. No motion or articulation claimed.

Baseline retry: 10 µm collision coordinate quantization before hulling; up to 64 components. Original visual unchanged.
