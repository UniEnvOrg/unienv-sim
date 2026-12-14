# ABO B082VM7676: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

39 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 34 → 39 (budget 64). Lost through-rays and signed premature hits: 259 → 19. Baseline covered scan area 3.0763706 of 3.0763706 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,10,10,0,-0.11513235299999997,259,77,keep
fine0,133,1,11,35,1,-0.23605505699999993,77,73,keep
fine0,139,1,12,37,1,0.23605505699999993,73,41,keep
fine0,141,1,12,38,1,-0.15737003799999996,41,41,no_gain
fine0,142,1,12,38,1,-0.07868501899999998,41,43,no_gain
fine0,143,1,12,38,1,0.0,41,45,no_gain
fine0,144,1,12,38,1,0.07868501899999997,41,44,no_gain
fine0,145,1,12,38,1,0.15737003799999993,41,40,keep
fine0,141,1,12,40,1,-0.15737003799999996,40,40,no_gain
fine0,142,1,12,40,1,-0.07868501899999998,40,43,no_gain
fine0,143,1,12,40,1,0.0,40,44,no_gain
fine0,144,1,12,40,1,0.07868501899999997,40,43,no_gain
fine1,149,span,12,40,0,-0.08223739499999999,40,19,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 39 unchanged existing pieces + 17 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 10/22 patches, 16 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 2517, 'max_short_mm': 79.6348, 'phantom_cells': 2255, 'max_phantom_mm': 122.4302}; after {'missing': 4, 'short_cells': 172, 'max_short_mm': 79.6348, 'phantom_cells': 2255, 'max_phantom_mm': 122.4302}.

- #1 at [64, 31]: 183 cells, 24.506 cm³ deficit, accepted, 1 hulls.
- #2 at [64, 33]: 45 cells, 6.457 cm³ deficit, accepted, 1 hulls.
- #3 at [64, 146]: 4 cells, 0.509 cm³ deficit, no 3x3, 0 hulls.
- #4 at [65, 53]: 93 cells, 16.830 cm³ deficit, no 3x3, 0 hulls.
- #5 at [70, 63]: 148 cells, 17.913 cm³ deficit, accepted, 1 hulls.
- #6 at [73, 147]: 3 cells, 0.365 cm³ deficit, no 3x3, 0 hulls.
- #7 at [111, 56]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #8 at [120, 27]: 150 cells, 19.307 cm³ deficit, accepted, 1 hulls.
- #9 at [121, 122]: 228 cells, 33.538 cm³ deficit, accepted, 4 hulls.
- #10 at [128, 22]: 107 cells, 21.749 cm³ deficit, accepted, 4 hulls.
- #11 at [132, 3]: 109 cells, 13.829 cm³ deficit, accepted, 1 hulls.
- #12 at [132, 38]: 1200 cells, 159.038 cm³ deficit, accepted, 1 hulls.
- #13 at [132, 137]: 145 cells, 21.947 cm³ deficit, accepted, 1 hulls.
- #14 at [136, 16]: 21 cells, 3.942 cm³ deficit, no 3x3, 0 hulls.
- #15 at [146, 11]: 30 cells, 3.488 cm³ deficit, accepted, 1 hulls.
- #16 at [157, 7]: 6 cells, 1.342 cm³ deficit, no 3x3, 0 hulls.
- #17 at [158, 148]: 7 cells, 2.533 cm³ deficit, no 3x3, 0 hulls.
- #18 at [159, 131]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #19 at [160, 129]: 2 cells, 0.224 cm³ deficit, no 3x3, 0 hulls.
- #20 at [161, 44]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #21 at [161, 46]: 32 cells, 6.699 cm³ deficit, no 3x3, 0 hulls.
- #22 at [161, 128]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
back: 1/7 patches, 1 hulls; skipped 21 without a hit and 0 with d>80 mm. Before {'missing': 21, 'short_cells': 2872, 'max_short_mm': 42.3966, 'phantom_cells': 122, 'max_phantom_mm': 27.9971}; after {'missing': 15, 'short_cells': 8, 'max_short_mm': 24.9538, 'phantom_cells': 122, 'max_phantom_mm': 27.9971}.

- #1 at [27, 133]: 2861 cells, 1280.611 cm³ deficit, accepted, 1 hulls.
- #2 at [125, 169]: 3 cells, 1.557 cm³ deficit, no 3x3, 0 hulls.
- #3 at [127, 162]: 2 cells, 0.974 cm³ deficit, no 3x3, 0 hulls.
- #4 at [127, 171]: 2 cells, 1.155 cm³ deficit, no 3x3, 0 hulls.
- #5 at [128, 158]: 2 cells, 0.605 cm³ deficit, no 3x3, 0 hulls.
- #6 at [128, 170]: 1 cells, 0.295 cm³ deficit, no 3x3, 0 hulls.
- #7 at [129, 155]: 1 cells, 0.232 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 19 residual horizontal events. Final proxy: 56 convex pieces. No motion or articulation claimed.
