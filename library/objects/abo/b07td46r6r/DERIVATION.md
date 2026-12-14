# ABO B07TD46R6R: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 33 → 20. Baseline covered scan area 1.5082021 of 1.5082021 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,161,1,2,2,1,-0.14549998799999997,33,30,keep
fine0,137,1,5,4,2,0.4250069699999999,30,28,keep
fine0,162,1,3,49,2,0.5100083639999998,28,20,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 51 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/11 patches, 2 hulls; skipped 25 without a hit and 10 with d>80 mm. Before {'missing': 25, 'short_cells': 516, 'max_short_mm': 365.2055, 'phantom_cells': 3925, 'max_phantom_mm': 141.9153}; after {'missing': 25, 'short_cells': 28, 'max_short_mm': 365.2055, 'phantom_cells': 3998, 'max_phantom_mm': 141.9153}.

- #1 at [42, 9]: 5 cells, 0.635 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 88]: 3 cells, 0.315 cm³ deficit, no 3x3, 0 hulls.
- #3 at [70, 2]: 2 cells, 0.279 cm³ deficit, no 3x3, 0 hulls.
- #4 at [81, 9]: 2 cells, 0.221 cm³ deficit, no 3x3, 0 hulls.
- #5 at [82, 87]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #6 at [84, 10]: 2 cells, 0.244 cm³ deficit, no 3x3, 0 hulls.
- #7 at [85, 86]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #8 at [86, 11]: 41 cells, 5.240 cm³ deficit, accepted, 1 hulls.
- #9 at [88, 85]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #10 at [91, 19]: 447 cells, 89.769 cm³ deficit, accepted, 1 hulls.
- #11 at [98, 18]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
back: 1/5 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 147, 'max_short_mm': 19.7955, 'phantom_cells': 2107, 'max_phantom_mm': 45.4496}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 8.1255, 'phantom_cells': 2107, 'max_phantom_mm': 45.4496}.

- #1 at [14, 154]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #2 at [15, 157]: 1 cells, 0.131 cm³ deficit, no 3x3, 0 hulls.
- #3 at [17, 162]: 1 cells, 0.197 cm³ deficit, no 3x3, 0 hulls.
- #4 at [18, 164]: 1 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #5 at [73, 144]: 143 cells, 21.002 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 20 residual horizontal events. Final proxy: 54 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. Single complete scan; no pack mass applied.
