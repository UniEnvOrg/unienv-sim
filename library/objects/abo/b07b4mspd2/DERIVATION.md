# ABO B07B4MSPD2: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 39 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.9330371 of 14.9330371 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/6 patches, 2 hulls; skipped 0 without a hit and 75 with d>80 mm. Before {'missing': 0, 'short_cells': 32186, 'max_short_mm': 224.6257, 'phantom_cells': 1, 'max_phantom_mm': 32.0572}; after {'missing': 0, 'short_cells': 31944, 'max_short_mm': 224.6257, 'phantom_cells': 1, 'max_phantom_mm': 32.0572}.

- #1 at [72, 26]: 31856 cells, 7828.326 cm³ deficit, remaining budget, 0 hulls.
- #2 at [77, 35]: 2 cells, 0.237 cm³ deficit, no 3x3, 0 hulls.
- #3 at [80, 254]: 192 cells, 23.496 cm³ deficit, accepted, 1 hulls.
- #4 at [142, 181]: 50 cells, 5.596 cm³ deficit, accepted, 1 hulls.
- #5 at [169, 205]: 8 cells, 0.819 cm³ deficit, no 3x3, 0 hulls.
- #6 at [186, 35]: 3 cells, 0.476 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 3 hulls; skipped 10 without a hit and 0 with d>80 mm. Before {'missing': 10, 'short_cells': 5418, 'max_short_mm': 31.2329, 'phantom_cells': 0, 'max_phantom_mm': 1.107}; after {'missing': 10, 'short_cells': 25, 'max_short_mm': 7.147, 'phantom_cells': 2, 'max_phantom_mm': 4.1554}.

- #1 at [23, 139]: 155 cells, 63.527 cm³ deficit, accepted, 1 hulls.
- #2 at [27, 123]: 5238 cells, 1498.885 cm³ deficit, accepted, 2 hulls.
- #3 at [177, 190]: 12 cells, 1.433 cm³ deficit, no 3x3, 0 hulls.
- #4 at [190, 190]: 13 cells, 2.003 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 53 convex pieces. No motion or articulation claimed.
