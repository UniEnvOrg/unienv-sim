# ABO B07BW8P2F7: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 22 → 23 (budget 64). Lost through-rays and signed premature hits: 9 → 6. Baseline covered scan area 10.5973531 of 10.5973531 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,35,1,2,2,1,-0.49530054599999984,9,6,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 23 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/13 patches, 6 hulls; skipped 0 without a hit and 22 with d>80 mm. Before {'missing': 0, 'short_cells': 16840, 'max_short_mm': 261.0003, 'phantom_cells': 47, 'max_phantom_mm': 6.9884}; after {'missing': 0, 'short_cells': 753, 'max_short_mm': 261.0003, 'phantom_cells': 47, 'max_phantom_mm': 6.9884}.

- #1 at [56, 161]: 396 cells, 162.576 cm³ deficit, accepted, 2 hulls.
- #2 at [58, 304]: 159 cells, 74.638 cm³ deficit, no 3x3, 0 hulls.
- #3 at [63, 36]: 6554 cells, 918.841 cm³ deficit, accepted, 1 hulls.
- #4 at [63, 174]: 8459 cells, 1284.165 cm³ deficit, accepted, 1 hulls.
- #5 at [81, 24]: 43 cells, 4.731 cm³ deficit, no 3x3, 0 hulls.
- #6 at [81, 172]: 56 cells, 5.826 cm³ deficit, accepted, 1 hulls.
- #7 at [83, 167]: 3 cells, 0.303 cm³ deficit, no 3x3, 0 hulls.
- #8 at [87, 141]: 660 cells, 80.249 cm³ deficit, accepted, 1 hulls.
- #9 at [89, 170]: 37 cells, 3.780 cm³ deficit, no 3x3, 0 hulls.
- #10 at [140, 23]: 16 cells, 8.138 cm³ deficit, no 3x3, 0 hulls.
- #11 at [160, 163]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #12 at [162, 31]: 215 cells, 76.698 cm³ deficit, no 3x3, 0 hulls.
- #13 at [164, 169]: 219 cells, 98.372 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2136, 'max_short_mm': 36.3242, 'phantom_cells': 153, 'max_phantom_mm': 11.5297}; after {'missing': 0, 'short_cells': 3, 'max_short_mm': 4.9204, 'phantom_cells': 203, 'max_phantom_mm': 11.5297}.

- #1 at [167, 109]: 2133 cells, 701.982 cm³ deficit, accepted, 2 hulls.
- #2 at [169, 157]: 3 cells, 0.347 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 6 residual horizontal events. Final proxy: 31 convex pieces. No motion or articulation claimed.
