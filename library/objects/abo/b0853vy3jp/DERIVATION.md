# ABO B0853VY3JP: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 13 → 7. Baseline covered scan area 5.5515980 of 5.6842949 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,267,span,12,12,1,-0.16907981599999997,13,7,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 49 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/5 patches, 15 hulls; skipped 0 without a hit and 9 with d>80 mm. Before {'missing': 0, 'short_cells': 7183, 'max_short_mm': 112.3151, 'phantom_cells': 0, 'max_phantom_mm': 2.5991}; after {'missing': 0, 'short_cells': 2966, 'max_short_mm': 112.3151, 'phantom_cells': 0, 'max_phantom_mm': 3.3209}.

- #1 at [72, 24]: 1527 cells, 407.226 cm³ deficit, remaining budget, 0 hulls.
- #2 at [73, 44]: 4092 cells, 680.775 cm³ deficit, accepted, 14 hulls.
- #3 at [136, 50]: 125 cells, 13.592 cm³ deficit, accepted, 1 hulls.
- #4 at [152, 142]: 15 cells, 3.780 cm³ deficit, no 3x3, 0 hulls.
- #5 at [154, 23]: 1415 cells, 412.956 cm³ deficit, remaining budget, 0 hulls.
back: 0/6 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1788, 'max_short_mm': 18.7427, 'phantom_cells': 13, 'max_phantom_mm': 9.2066}; after {'missing': 0, 'short_cells': 1788, 'max_short_mm': 18.7427, 'phantom_cells': 13, 'max_phantom_mm': 9.2066}.

- #1 at [28, 167]: 3 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.
- #2 at [29, 113]: 1781 cells, 498.937 cm³ deficit, remaining budget, 0 hulls.
- #3 at [41, 163]: 1 cells, 0.155 cm³ deficit, no 3x3, 0 hulls.
- #4 at [129, 166]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #5 at [132, 167]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #6 at [136, 168]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 7 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
