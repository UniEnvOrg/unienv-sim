# ABO B07BW8PWGV: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 27 → 27 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 5.8684803 of 5.8684803 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 27 unchanged existing pieces + 2 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/6 patches, 2 hulls; skipped 0 without a hit and 7 with d>80 mm. Before {'missing': 0, 'short_cells': 6479, 'max_short_mm': 115.0355, 'phantom_cells': 42, 'max_phantom_mm': 7.6217}; after {'missing': 0, 'short_cells': 15, 'max_short_mm': 115.0355, 'phantom_cells': 42, 'max_phantom_mm': 7.6217}.

- #1 at [65, 33]: 5544 cells, 1028.907 cm³ deficit, accepted, 1 hulls.
- #2 at [71, 122]: 920 cells, 143.895 cm³ deficit, accepted, 1 hulls.
- #3 at [153, 28]: 3 cells, 0.461 cm³ deficit, no 3x3, 0 hulls.
- #4 at [154, 31]: 2 cells, 0.216 cm³ deficit, no 3x3, 0 hulls.
- #5 at [155, 30]: 1 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #6 at [156, 37]: 2 cells, 1.194 cm³ deficit, no 3x3, 0 hulls.
back: 0/4 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4984, 'max_short_mm': 25.9522, 'phantom_cells': 0, 'max_phantom_mm': 3.1816}; after {'missing': 0, 'short_cells': 4984, 'max_short_mm': 25.9522, 'phantom_cells': 0, 'max_phantom_mm': 3.1816}.

- #1 at [27, 108]: 4977 cells, 1904.846 cm³ deficit, remaining budget, 0 hulls.
- #2 at [28, 169]: 5 cells, 0.662 cm³ deficit, no 3x3, 0 hulls.
- #3 at [29, 175]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #4 at [30, 180]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 29 convex pieces. No motion or articulation claimed.
