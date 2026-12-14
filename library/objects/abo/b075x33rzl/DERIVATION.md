# ABO B075X33RZL: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 36 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 193 → 29. Baseline covered scan area 6.0343173 of 6.0343173 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,44,span,11,11,0,-0.060876407899999985,193,67,keep
fine0,119,1,12,49,1,-0.22497898799999996,67,32,keep
fine0,262,span,18,16,1,0.0,32,29,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 51 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/4 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 7566, 'max_short_mm': 11.4759, 'phantom_cells': 315, 'max_phantom_mm': 155.4737}; after {'missing': 0, 'short_cells': 2, 'max_short_mm': 8.9004, 'phantom_cells': 315, 'max_phantom_mm': 155.4737}.

- #1 at [75, 20]: 7562 cells, 1225.705 cm³ deficit, accepted, 1 hulls.
- #2 at [120, 89]: 2 cells, 0.200 cm³ deficit, no 3x3, 0 hulls.
- #3 at [167, 19]: 1 cells, 0.223 cm³ deficit, no 3x3, 0 hulls.
- #4 at [169, 135]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
back: 1/5 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2989, 'max_short_mm': 72.3801, 'phantom_cells': 420, 'max_phantom_mm': 196.1128}; after {'missing': 0, 'short_cells': 18, 'max_short_mm': 72.3801, 'phantom_cells': 420, 'max_phantom_mm': 196.1128}.

- #1 at [21, 119]: 2971 cells, 1140.452 cm³ deficit, accepted, 7 hulls.
- #2 at [88, 180]: 4 cells, 7.044 cm³ deficit, no 3x3, 0 hulls.
- #3 at [92, 181]: 6 cells, 10.178 cm³ deficit, no 3x3, 0 hulls.
- #4 at [124, 186]: 3 cells, 0.555 cm³ deficit, no 3x3, 0 hulls.
- #5 at [133, 162]: 5 cells, 1.296 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 29 residual horizontal events. Final proxy: 59 convex pieces. No motion or articulation claimed.
