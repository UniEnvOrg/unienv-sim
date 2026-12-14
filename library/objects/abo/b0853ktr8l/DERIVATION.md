# ABO B0853KTR8L: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

35 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 35 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.5125915 of 1.5127393 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 35 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/9 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2564, 'max_short_mm': 34.6361, 'phantom_cells': 0, 'max_phantom_mm': 0.2527}; after {'missing': 0, 'short_cells': 34, 'max_short_mm': 6.6421, 'phantom_cells': 0, 'max_phantom_mm': 0.2527}.

- #1 at [34, 4]: 55 cells, 20.670 cm³ deficit, accepted, 1 hulls.
- #2 at [35, 93]: 12 cells, 1.327 cm³ deficit, no 3x3, 0 hulls.
- #3 at [40, 44]: 667 cells, 83.751 cm³ deficit, accepted, 1 hulls.
- #4 at [47, 2]: 470 cells, 65.132 cm³ deficit, accepted, 1 hulls.
- #5 at [47, 77]: 648 cells, 93.683 cm³ deficit, accepted, 1 hulls.
- #6 at [66, 18]: 71 cells, 7.379 cm³ deficit, accepted, 1 hulls.
- #7 at [89, 94]: 20 cells, 3.033 cm³ deficit, no 3x3, 0 hulls.
- #8 at [98, 15]: 619 cells, 80.162 cm³ deficit, accepted, 1 hulls.
- #9 at [111, 5]: 2 cells, 0.271 cm³ deficit, no 3x3, 0 hulls.
back: 3/6 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 134, 'max_short_mm': 17.2541, 'phantom_cells': 946, 'max_phantom_mm': 12.5974}; after {'missing': 0, 'short_cells': 41, 'max_short_mm': 7.201, 'phantom_cells': 946, 'max_phantom_mm': 12.5974}.

- #1 at [3, 202]: 25 cells, 5.770 cm³ deficit, accepted, 1 hulls.
- #2 at [9, 183]: 48 cells, 6.392 cm³ deficit, accepted, 1 hulls.
- #3 at [20, 183]: 31 cells, 4.255 cm³ deficit, no 3x3, 0 hulls.
- #4 at [58, 209]: 6 cells, 0.775 cm³ deficit, no 3x3, 0 hulls.
- #5 at [82, 206]: 4 cells, 0.481 cm³ deficit, no 3x3, 0 hulls.
- #6 at [88, 201]: 20 cells, 2.883 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 44 convex pieces. No motion or articulation claimed.
