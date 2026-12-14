# ABO B075X5T677: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

13 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 12 → 13 (budget 64). Lost through-rays and signed premature hits: 35 → 17. Baseline covered scan area 2.8066694 of 2.8066694 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,105,0,4,4,1,-0.294275754,35,17,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 13 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/10 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 902, 'max_short_mm': 14.0854, 'phantom_cells': 191, 'max_phantom_mm': 4.4647}; after {'missing': 0, 'short_cells': 149, 'max_short_mm': 14.0854, 'phantom_cells': 191, 'max_phantom_mm': 4.4647}.

- #1 at [49, 16]: 16 cells, 1.657 cm³ deficit, no 3x3, 0 hulls.
- #2 at [49, 39]: 258 cells, 29.949 cm³ deficit, accepted, 1 hulls.
- #3 at [49, 62]: 93 cells, 9.617 cm³ deficit, accepted, 1 hulls.
- #4 at [49, 104]: 136 cells, 14.892 cm³ deficit, accepted, 1 hulls.
- #5 at [76, 192]: 133 cells, 25.446 cm³ deficit, no 3x3, 0 hulls.
- #6 at [167, 111]: 66 cells, 6.918 cm³ deficit, accepted, 1 hulls.
- #7 at [169, 174]: 58 cells, 6.068 cm³ deficit, accepted, 1 hulls.
- #8 at [182, 171]: 20 cells, 2.060 cm³ deficit, accepted, 1 hulls.
- #9 at [186, 4]: 83 cells, 9.694 cm³ deficit, accepted, 1 hulls.
- #10 at [189, 166]: 39 cells, 4.370 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 17 residual horizontal events. Final proxy: 21 convex pieces. No motion or articulation claimed.
