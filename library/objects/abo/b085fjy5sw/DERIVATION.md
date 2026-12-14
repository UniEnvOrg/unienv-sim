# ABO B085FJY5SW: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 37 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 9.5109995 of 9.5109995 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/21 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 467, 'max_short_mm': 33.1762, 'phantom_cells': 330, 'max_phantom_mm': 39.1339}; after {'missing': 0, 'short_cells': 189, 'max_short_mm': 33.1762, 'phantom_cells': 330, 'max_phantom_mm': 39.1339}.

- #1 at [65, 26]: 87 cells, 28.986 cm³ deficit, accepted, 1 hulls.
- #2 at [71, 158]: 26 cells, 6.302 cm³ deficit, no 3x3, 0 hulls.
- #3 at [84, 41]: 10 cells, 3.172 cm³ deficit, no 3x3, 0 hulls.
- #4 at [88, 150]: 7 cells, 2.989 cm³ deficit, no 3x3, 0 hulls.
- #5 at [93, 42]: 50 cells, 13.191 cm³ deficit, no 3x3, 0 hulls.
- #6 at [94, 47]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #7 at [95, 53]: 10 cells, 1.058 cm³ deficit, no 3x3, 0 hulls.
- #8 at [97, 149]: 44 cells, 8.805 cm³ deficit, no 3x3, 0 hulls.
- #9 at [98, 144]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #10 at [135, 41]: 3 cells, 0.445 cm³ deficit, no 3x3, 0 hulls.
- #11 at [169, 119]: 191 cells, 21.035 cm³ deficit, accepted, 1 hulls.
- #12 at [191, 40]: 6 cells, 1.038 cm³ deficit, no 3x3, 0 hulls.
- #13 at [192, 152]: 2 cells, 0.370 cm³ deficit, no 3x3, 0 hulls.
- #14 at [196, 39]: 2 cells, 0.296 cm³ deficit, no 3x3, 0 hulls.
- #15 at [198, 38]: 2 cells, 0.259 cm³ deficit, no 3x3, 0 hulls.
- #16 at [198, 154]: 12 cells, 2.323 cm³ deficit, no 3x3, 0 hulls.
- #17 at [200, 37]: 1 cells, 0.192 cm³ deficit, no 3x3, 0 hulls.
- #18 at [201, 35]: 5 cells, 1.119 cm³ deficit, no 3x3, 0 hulls.
- #19 at [204, 158]: 3 cells, 1.536 cm³ deficit, no 3x3, 0 hulls.
- #20 at [205, 34]: 1 cells, 0.192 cm³ deficit, no 3x3, 0 hulls.
- #21 at [206, 153]: 3 cells, 0.346 cm³ deficit, no 3x3, 0 hulls.
back: 5/12 patches, 10 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6110, 'max_short_mm': 39.2415, 'phantom_cells': 287, 'max_phantom_mm': 22.016}; after {'missing': 0, 'short_cells': 36, 'max_short_mm': 7.3052, 'phantom_cells': 287, 'max_phantom_mm': 22.016}.

- #1 at [10, 163]: 606 cells, 151.414 cm³ deficit, accepted, 1 hulls.
- #2 at [12, 196]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #3 at [15, 153]: 42 cells, 5.934 cm³ deficit, accepted, 1 hulls.
- #4 at [22, 127]: 31 cells, 3.972 cm³ deficit, accepted, 1 hulls.
- #5 at [32, 165]: 4667 cells, 1029.356 cm³ deficit, accepted, 4 hulls.
- #6 at [36, 176]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #7 at [38, 168]: 8 cells, 0.829 cm³ deficit, no 3x3, 0 hulls.
- #8 at [43, 167]: 2 cells, 0.218 cm³ deficit, no 3x3, 0 hulls.
- #9 at [80, 164]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #10 at [155, 189]: 20 cells, 2.689 cm³ deficit, no 3x3, 0 hulls.
- #11 at [160, 156]: 726 cells, 213.039 cm³ deficit, accepted, 3 hulls.
- #12 at [160, 173]: 5 cells, 0.562 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 60 convex pieces. No motion or articulation claimed.
