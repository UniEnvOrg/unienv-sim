# ABO B07JKTRKJ7: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 17 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 9 → 26 (budget 64). Lost through-rays and signed premature hits: 145 → 9. Baseline covered scan area 1.2122698 of 1.2122698 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,154,1,0,0,1,-0.16192496699999995,145,134,keep
fine0,155,1,1,10,1,-0.10794997799999997,134,134,no_gain
fine0,156,1,1,10,1,-0.05397498899999999,134,133,keep
fine0,157,1,2,12,2,0.44837334474999985,133,131,keep
fine0,164,1,3,14,2,0.46786783799999987,131,125,keep
fine0,164,1,4,16,1,0.0,125,118,keep
fine0,165,1,5,18,2,0.46786783799999987,118,,degenerate
fine0,172,1,5,18,2,0.48736233124999984,118,118,no_gain
fine0,179,1,5,18,2,0.5068568244999999,118,118,no_gain
fine0,186,1,5,18,2,0.5263513177499998,118,118,no_gain
fine0,193,1,5,18,2,0.5458458109999998,118,118,no_gain
fine0,200,1,5,18,2,0.5653403042499998,118,118,no_gain
fine0,207,1,5,18,2,0.5848347974999999,118,118,no_gain
fine0,214,1,5,18,2,0.6043292907499997,118,113,keep
fine0,221,1,6,20,1,0.05397498899999997,113,108,keep
fine0,222,1,7,22,1,0.10794997799999995,108,98,keep
fine0,223,1,8,24,1,0.16192496699999995,98,86,keep
fine1,220,span,0,9,0,0.0,86,76,keep
fine0,165,1,6,19,1,0.05397498899999997,76,69,keep
fine1,220,span,11,26,0,0.0,69,57,keep
fine0,166,1,7,30,1,0.10794997799999995,57,48,keep
fine0,162,1,2,11,2,0.46786783799999987,48,16,keep
fine0,167,1,9,34,1,0.16192496699999995,16,11,keep
depth+x,18470,early,10,38,2,0.5458458109999998,824,813,keep
depth+x,15341,early,5,15,1,0.07596479933333333,815,770,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +x early 129.98 cm² (6.169%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 26 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/2 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5, 'max_short_mm': 6.0139, 'phantom_cells': 3293, 'max_phantom_mm': 147.7907}; after {'missing': 0, 'short_cells': 5, 'max_short_mm': 6.0139, 'phantom_cells': 3293, 'max_phantom_mm': 147.7907}.

- #1 at [108, 21]: 1 cells, 0.148 cm³ deficit, no 3x3, 0 hulls.
- #2 at [108, 39]: 4 cells, 0.515 cm³ deficit, no 3x3, 0 hulls.
back: 4/7 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 444, 'max_short_mm': 16.3638, 'phantom_cells': 335, 'max_phantom_mm': 29.2017}; after {'missing': 0, 'short_cells': 24, 'max_short_mm': 9.1745, 'phantom_cells': 346, 'max_phantom_mm': 29.2017}.

- #1 at [20, 123]: 110 cells, 27.206 cm³ deficit, accepted, 1 hulls.
- #2 at [39, 141]: 72 cells, 9.999 cm³ deficit, accepted, 1 hulls.
- #3 at [40, 152]: 1 cells, 0.161 cm³ deficit, no 3x3, 0 hulls.
- #4 at [42, 117]: 46 cells, 5.797 cm³ deficit, accepted, 1 hulls.
- #5 at [49, 152]: 18 cells, 2.748 cm³ deficit, no 3x3, 0 hulls.
- #6 at [62, 126]: 192 cells, 24.790 cm³ deficit, accepted, 1 hulls.
- #7 at [83, 142]: 5 cells, 0.598 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 9 residual horizontal events. Final proxy: 30 convex pieces. No motion or articulation claimed.
