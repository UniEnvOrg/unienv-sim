# ABO B07PC1FXK4: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 19 → 19 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 9.6193126 of 9.6193126 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 19 unchanged existing pieces + 25 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/7 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2783, 'max_short_mm': 32.8809, 'phantom_cells': 7565, 'max_phantom_mm': 21.6267}; after {'missing': 0, 'short_cells': 5, 'max_short_mm': 4.1951, 'phantom_cells': 7578, 'max_phantom_mm': 21.6267}.

- #1 at [63, 22]: 2072 cells, 577.591 cm³ deficit, accepted, 3 hulls.
- #2 at [64, 26]: 233 cells, 33.270 cm³ deficit, accepted, 1 hulls.
- #3 at [77, 37]: 82 cells, 8.704 cm³ deficit, accepted, 1 hulls.
- #4 at [141, 112]: 116 cells, 13.253 cm³ deficit, accepted, 1 hulls.
- #5 at [143, 70]: 207 cells, 25.414 cm³ deficit, accepted, 1 hulls.
- #6 at [145, 39]: 68 cells, 7.327 cm³ deficit, accepted, 1 hulls.
- #7 at [146, 160]: 5 cells, 0.513 cm³ deficit, no 3x3, 0 hulls.
back: 3/7 patches, 17 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3681, 'max_short_mm': 23.0676, 'phantom_cells': 764, 'max_phantom_mm': 24.4075}; after {'missing': 0, 'short_cells': 40, 'max_short_mm': 6.4688, 'phantom_cells': 783, 'max_phantom_mm': 24.4075}.

- #1 at [22, 139]: 10 cells, 1.197 cm³ deficit, no 3x3, 0 hulls.
- #2 at [22, 116]: 3066 cells, 792.317 cm³ deficit, accepted, 14 hulls.
- #3 at [23, 101]: 19 cells, 2.354 cm³ deficit, accepted, 1 hulls.
- #4 at [23, 153]: 3 cells, 0.318 cm³ deficit, no 3x3, 0 hulls.
- #5 at [100, 177]: 26 cells, 3.522 cm³ deficit, no 3x3, 0 hulls.
- #6 at [117, 101]: 556 cells, 109.188 cm³ deficit, accepted, 2 hulls.
- #7 at [135, 175]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 1 residual horizontal events. Final proxy: 44 convex pieces. No motion or articulation claimed.
