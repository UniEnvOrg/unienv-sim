# ABO B07G34D1DR: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

36 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 36 (budget 64). Lost through-rays and signed premature hits: 10 → 6. Baseline covered scan area 9.3160779 of 9.3160779 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,42,1,6,6,1,-0.5177021039999998,10,6,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 36 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/7 patches, 6 hulls; skipped 14 without a hit and 43 with d>80 mm. Before {'missing': 14, 'short_cells': 3510, 'max_short_mm': 246.0596, 'phantom_cells': 5300, 'max_phantom_mm': 28.2569}; after {'missing': 14, 'short_cells': 48, 'max_short_mm': 246.0596, 'phantom_cells': 5453, 'max_phantom_mm': 28.2569}.

- #1 at [68, 167]: 2202 cells, 325.174 cm³ deficit, accepted, 3 hulls.
- #2 at [74, 130]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #3 at [74, 139]: 1 cells, 0.137 cm³ deficit, no 3x3, 0 hulls.
- #4 at [75, 140]: 2 cells, 0.209 cm³ deficit, no 3x3, 0 hulls.
- #5 at [79, 44]: 304 cells, 64.388 cm³ deficit, accepted, 1 hulls.
- #6 at [155, 43]: 956 cells, 517.938 cm³ deficit, accepted, 2 hulls.
- #7 at [156, 43]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
back: 3/13 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1245, 'max_short_mm': 32.7303, 'phantom_cells': 965, 'max_phantom_mm': 31.0728}; after {'missing': 0, 'short_cells': 90, 'max_short_mm': 30.2403, 'phantom_cells': 967, 'max_phantom_mm': 31.0728}.

- #1 at [43, 114]: 627 cells, 133.586 cm³ deficit, accepted, 4 hulls.
- #2 at [55, 175]: 6 cells, 0.653 cm³ deficit, no 3x3, 0 hulls.
- #3 at [80, 167]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #4 at [81, 172]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #5 at [94, 160]: 129 cells, 15.599 cm³ deficit, accepted, 1 hulls.
- #6 at [102, 142]: 28 cells, 3.326 cm³ deficit, no 3x3, 0 hulls.
- #7 at [106, 154]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #8 at [121, 141]: 4 cells, 0.470 cm³ deficit, no 3x3, 0 hulls.
- #9 at [126, 140]: 3 cells, 0.340 cm³ deficit, no 3x3, 0 hulls.
- #10 at [131, 133]: 399 cells, 75.232 cm³ deficit, accepted, 2 hulls.
- #11 at [145, 171]: 9 cells, 0.968 cm³ deficit, no 3x3, 0 hulls.
- #12 at [150, 154]: 2 cells, 0.205 cm³ deficit, no 3x3, 0 hulls.
- #13 at [169, 113]: 35 cells, 9.252 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 6 residual horizontal events. Final proxy: 49 convex pieces. No motion or articulation claimed.
