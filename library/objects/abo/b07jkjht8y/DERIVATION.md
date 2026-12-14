# ABO B07JKJHT8Y: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

28 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 19 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 9 → 28 (budget 64). Lost through-rays and signed premature hits: 134 → 8. Baseline covered scan area 1.2721291 of 1.2721291 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,161,1,0,0,1,-0.17693639399999997,134,124,keep
fine0,161,1,1,10,1,-0.17693639399999997,124,,degenerate
fine0,162,1,1,10,1,-0.11795759599999998,124,124,no_gain
fine0,163,1,1,10,1,-0.05897879799999999,124,123,keep
fine0,164,1,2,12,2,0.4768596119999998,123,120,keep
fine0,171,1,3,14,1,0.0,120,112,keep
fine0,172,1,4,16,2,0.49672876249999987,112,111,keep
fine0,172,1,5,18,2,0.49672876249999987,111,,degenerate
fine0,179,1,5,18,2,0.5165979129999998,111,113,no_gain
fine0,186,1,5,18,2,0.5364670634999997,111,114,no_gain
fine0,193,1,5,18,2,0.5563362139999998,111,114,no_gain
fine0,200,1,5,18,2,0.5762053644999998,111,114,no_gain
fine0,207,1,5,18,2,0.5960745149999997,111,116,no_gain
fine0,214,1,5,18,2,0.6159436654999997,111,115,no_gain
fine0,221,1,5,18,2,0.6358128159999997,111,94,keep
fine1,221,span,0,9,0,0.05499099799999998,94,81,keep
fine0,161,1,2,11,2,0.4768596119999998,81,55,keep
fine0,172,1,7,19,1,0.05897879799999998,55,49,keep
fine0,229,1,9,20,1,0.11795759599999996,49,38,keep
fine0,173,1,8,26,1,0.11795759599999996,38,33,keep
fine1,226,span,11,28,0,-0.05499099799999999,33,30,keep
fine1,226,span,0,21,2,0.6556819664999998,30,20,keep
fine0,174,1,10,30,1,0.17693639399999997,20,14,keep
depth+x,21285,early,11,36,2,0.5731101702010049,1285,1271,keep
depth+x,20739,early,0,33,2,0.5611287729145726,1295,1123,keep
depth+x,17113,early,6,13,1,0.07770855141891891,1108,1078,keep
depth+x,17716,early,9,17,1,0.121544144527027,1078,940,keep
depth+x,21292,early,15,38,1,0.21718543858108108,940,804,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +x early 202.29 cm² (8.455%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 28 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/2 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6, 'max_short_mm': 6.0813, 'phantom_cells': 2966, 'max_phantom_mm': 111.7455}; after {'missing': 0, 'short_cells': 6, 'max_short_mm': 6.0813, 'phantom_cells': 2966, 'max_phantom_mm': 111.7455}.

- #1 at [98, 75]: 5 cells, 0.633 cm³ deficit, no 3x3, 0 hulls.
- #2 at [102, 23]: 1 cells, 0.152 cm³ deficit, no 3x3, 0 hulls.
back: 5/14 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 319, 'max_short_mm': 11.8219, 'phantom_cells': 470, 'max_phantom_mm': 21.3287}; after {'missing': 0, 'short_cells': 18, 'max_short_mm': 8.6162, 'phantom_cells': 470, 'max_phantom_mm': 21.3287}.

- #1 at [24, 126]: 5 cells, 0.612 cm³ deficit, no 3x3, 0 hulls.
- #2 at [24, 143]: 90 cells, 18.854 cm³ deficit, accepted, 1 hulls.
- #3 at [42, 154]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #4 at [43, 148]: 60 cells, 11.170 cm³ deficit, accepted, 1 hulls.
- #5 at [47, 132]: 63 cells, 7.491 cm³ deficit, accepted, 1 hulls.
- #6 at [59, 145]: 34 cells, 3.840 cm³ deficit, accepted, 1 hulls.
- #7 at [81, 131]: 54 cells, 9.148 cm³ deficit, accepted, 1 hulls.
- #8 at [87, 151]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #9 at [89, 150]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #10 at [90, 149]: 2 cells, 0.242 cm³ deficit, no 3x3, 0 hulls.
- #11 at [92, 147]: 5 cells, 0.730 cm³ deficit, no 3x3, 0 hulls.
- #12 at [96, 146]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #13 at [98, 145]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #14 at [100, 144]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 8 residual horizontal events. Final proxy: 33 convex pieces. No motion or articulation claimed.
