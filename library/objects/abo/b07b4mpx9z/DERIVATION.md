# ABO B07B4MPX9Z: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

35 bounded convex pieces. Connected components subdivided by 26 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 35 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 16.3193101 of 16.3193101 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 35 unchanged existing pieces + 24 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/5 patches, 20 hulls; skipped 0 without a hit and 267 with d>80 mm. Before {'missing': 0, 'short_cells': 35181, 'max_short_mm': 219.7452, 'phantom_cells': 2, 'max_phantom_mm': 57.9683}; after {'missing': 0, 'short_cells': 104, 'max_short_mm': 219.7452, 'phantom_cells': 36, 'max_phantom_mm': 57.9683}.

- #1 at [72, 23]: 34281 cells, 8345.731 cm³ deficit, accepted, 18 hulls.
- #2 at [79, 59]: 359 cells, 43.980 cm³ deficit, accepted, 1 hulls.
- #3 at [80, 282]: 269 cells, 32.214 cm³ deficit, accepted, 1 hulls.
- #4 at [181, 235]: 3 cells, 1.274 cm³ deficit, no 3x3, 0 hulls.
- #5 at [182, 458]: 2 cells, 0.720 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 4 hulls; skipped 10 without a hit and 0 with d>80 mm. Before {'missing': 10, 'short_cells': 6588, 'max_short_mm': 34.9065, 'phantom_cells': 0, 'max_phantom_mm': 0.8312}; after {'missing': 10, 'short_cells': 3, 'max_short_mm': 4.2859, 'phantom_cells': 0, 'max_phantom_mm': 3.6455}.

- #1 at [22, 139]: 157 cells, 65.255 cm³ deficit, accepted, 1 hulls.
- #2 at [27, 122]: 6413 cells, 2170.159 cm³ deficit, accepted, 3 hulls.
- #3 at [29, 187]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #4 at [36, 187]: 2 cells, 0.208 cm³ deficit, no 3x3, 0 hulls.
- #5 at [192, 190]: 15 cells, 1.785 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 59 convex pieces. No motion or articulation claimed.
