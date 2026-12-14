# ABO B073GCWSTH: bench

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB. Reversed triangle winding and normals on components [3, 20, 21, 27, 28, 29] to face outward.

31 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 24 → 31 (budget 64). Lost through-rays and signed premature hits: 14 → 3. Baseline covered scan area 3.5001014 of 3.5015024 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,15,span,1,1,1,-0.1369584412,14,11,keep
coarse0,18,span,2,25,1,-0.0342396103,11,9,keep
coarse0,20,span,3,27,1,0.0342396103,9,7,keep
coarse0,22,span,4,29,1,0.1027188309,7,6,keep
coarse0,23,span,5,31,2,0.1493835168,6,5,keep
coarse1,13,span,1,24,0,-0.42435718499999997,5,4,keep
coarse1,14,span,2,35,0,-0.3536309875,4,3,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 31 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/11 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 235, 'max_short_mm': 57.2622, 'phantom_cells': 2264, 'max_phantom_mm': 17.1285}; after {'missing': 0, 'short_cells': 235, 'max_short_mm': 57.2622, 'phantom_cells': 2264, 'max_phantom_mm': 17.1285}.

- #1 at [51, 2]: 19 cells, 10.773 cm³ deficit, no 3x3, 0 hulls.
- #2 at [51, 95]: 13 cells, 2.620 cm³ deficit, no 3x3, 0 hulls.
- #3 at [116, 94]: 105 cells, 69.502 cm³ deficit, no 3x3, 0 hulls.
- #4 at [137, 2]: 50 cells, 33.376 cm³ deficit, no 3x3, 0 hulls.
- #5 at [192, 3]: 4 cells, 0.571 cm³ deficit, no 3x3, 0 hulls.
- #6 at [197, 4]: 1 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #7 at [197, 93]: 1 cells, 0.180 cm³ deficit, no 3x3, 0 hulls.
- #8 at [198, 6]: 2 cells, 0.395 cm³ deficit, no 3x3, 0 hulls.
- #9 at [198, 91]: 1 cells, 0.345 cm³ deficit, no 3x3, 0 hulls.
- #10 at [199, 16]: 2 cells, 1.839 cm³ deficit, no 3x3, 0 hulls.
- #11 at [199, 44]: 37 cells, 23.789 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 3 residual horizontal events. Final proxy: 31 convex pieces. No motion or articulation claimed.
