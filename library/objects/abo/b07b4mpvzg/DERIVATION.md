# ABO B07B4MPVZG: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 22 → 23 (budget 64). Lost through-rays and signed premature hits: 8 → 2. Baseline covered scan area 11.3250479 of 11.3250479 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,36,1,3,3,1,-0.34329862399999994,8,2,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 23 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 10 hulls; skipped 0 without a hit and 65 with d>80 mm. Before {'missing': 0, 'short_cells': 15343, 'max_short_mm': 171.2928, 'phantom_cells': 992, 'max_phantom_mm': 9.8238}; after {'missing': 0, 'short_cells': 312, 'max_short_mm': 171.2928, 'phantom_cells': 992, 'max_phantom_mm': 9.8238}.

- #1 at [50, 168]: 310 cells, 153.909 cm³ deficit, accepted, 6 hulls.
- #2 at [50, 317]: 93 cells, 18.685 cm³ deficit, no 3x3, 0 hulls.
- #3 at [55, 23]: 158 cells, 43.472 cm³ deficit, no 3x3, 0 hulls.
- #4 at [61, 178]: 5912 cells, 1099.507 cm³ deficit, accepted, 1 hulls.
- #5 at [62, 28]: 5912 cells, 1099.494 cm³ deficit, accepted, 1 hulls.
- #6 at [63, 249]: 1446 cells, 185.697 cm³ deficit, accepted, 1 hulls.
- #7 at [64, 100]: 1444 cells, 185.485 cm³ deficit, accepted, 1 hulls.
- #8 at [148, 319]: 2 cells, 1.966 cm³ deficit, no 3x3, 0 hulls.
- #9 at [167, 169]: 1 cells, 0.527 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2187, 'max_short_mm': 34.0138, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9426, 'phantom_cells': 0, 'max_phantom_mm': 3.4421}.

- #1 at [22, 118]: 2187 cells, 730.718 cm³ deficit, accepted, 5 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 2 residual horizontal events. Final proxy: 38 convex pieces. No motion or articulation claimed.
