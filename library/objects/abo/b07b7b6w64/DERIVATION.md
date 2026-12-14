# ABO B07B7B6W64: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

47 bounded convex pieces. Connected components subdivided by 37 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 47 → 47 (budget 64). Lost through-rays and signed premature hits: 9 → 9. Baseline covered scan area 1.8145337 of 1.8145337 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 47 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 10/16 patches, 11 hulls; skipped 35 without a hit and 0 with d>80 mm. Before {'missing': 35, 'short_cells': 3386, 'max_short_mm': 57.0166, 'phantom_cells': 236, 'max_phantom_mm': 14.0739}; after {'missing': 35, 'short_cells': 152, 'max_short_mm': 18.3881, 'phantom_cells': 236, 'max_phantom_mm': 14.0739}.

- #1 at [36, 67]: 28 cells, 8.780 cm³ deficit, no 3x3, 0 hulls.
- #2 at [39, 17]: 100 cells, 19.157 cm³ deficit, no 3x3, 0 hulls.
- #3 at [46, 15]: 15 cells, 1.613 cm³ deficit, accepted, 1 hulls.
- #4 at [46, 73]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [49, 94]: 44 cells, 5.477 cm³ deficit, accepted, 1 hulls.
- #6 at [54, 54]: 15 cells, 1.728 cm³ deficit, no 3x3, 0 hulls.
- #7 at [60, 82]: 264 cells, 40.791 cm³ deficit, accepted, 1 hulls.
- #8 at [61, 6]: 390 cells, 58.409 cm³ deficit, accepted, 1 hulls.
- #9 at [77, 6]: 453 cells, 82.080 cm³ deficit, accepted, 2 hulls.
- #10 at [77, 87]: 278 cells, 43.127 cm³ deficit, accepted, 1 hulls.
- #11 at [97, 35]: 824 cells, 133.774 cm³ deficit, accepted, 1 hulls.
- #12 at [114, 6]: 129 cells, 18.219 cm³ deficit, accepted, 1 hulls.
- #13 at [116, 23]: 809 cells, 129.714 cm³ deficit, accepted, 1 hulls.
- #14 at [116, 103]: 28 cells, 3.122 cm³ deficit, accepted, 1 hulls.
- #15 at [128, 6]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.
- #16 at [132, 97]: 7 cells, 0.997 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 2 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 1197, 'max_short_mm': 15.3258, 'phantom_cells': 867, 'max_phantom_mm': 11.1011}; after {'missing': 1, 'short_cells': 69, 'max_short_mm': 15.3258, 'phantom_cells': 867, 'max_phantom_mm': 11.1011}.

- #1 at [6, 104]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #2 at [6, 124]: 36 cells, 7.768 cm³ deficit, no 3x3, 0 hulls.
- #3 at [10, 150]: 930 cells, 163.201 cm³ deficit, accepted, 1 hulls.
- #4 at [41, 135]: 198 cells, 26.978 cm³ deficit, accepted, 1 hulls.
- #5 at [55, 125]: 7 cells, 0.742 cm³ deficit, no 3x3, 0 hulls.
- #6 at [107, 134]: 25 cells, 3.655 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 9 residual horizontal events. Final proxy: 60 convex pieces. No motion or articulation claimed.
