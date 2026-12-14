# ABO B07BKKXRVC: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 21 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 15.0070198 of 15.0070198 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/11 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 560, 'max_short_mm': 9.2094, 'phantom_cells': 20875, 'max_phantom_mm': 25.9725}; after {'missing': 0, 'short_cells': 23, 'max_short_mm': 9.2094, 'phantom_cells': 20875, 'max_phantom_mm': 25.9725}.

- #1 at [70, 209]: 2 cells, 0.423 cm³ deficit, no 3x3, 0 hulls.
- #2 at [71, 203]: 2 cells, 0.216 cm³ deficit, no 3x3, 0 hulls.
- #3 at [91, 329]: 103 cells, 13.627 cm³ deficit, accepted, 1 hulls.
- #4 at [92, 359]: 149 cells, 20.056 cm³ deficit, accepted, 1 hulls.
- #5 at [94, 299]: 23 cells, 2.440 cm³ deficit, accepted, 1 hulls.
- #6 at [127, 99]: 90 cells, 11.335 cm³ deficit, accepted, 1 hulls.
- #7 at [128, 71]: 45 cells, 5.109 cm³ deficit, accepted, 1 hulls.
- #8 at [130, 131]: 72 cells, 8.662 cm³ deficit, accepted, 1 hulls.
- #9 at [130, 200]: 10 cells, 1.026 cm³ deficit, accepted, 1 hulls.
- #10 at [131, 165]: 45 cells, 5.114 cm³ deficit, accepted, 1 hulls.
- #11 at [178, 359]: 19 cells, 2.705 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 2 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 10828, 'max_short_mm': 62.1645, 'phantom_cells': 0, 'max_phantom_mm': 3.5486}; after {'missing': 3, 'short_cells': 54, 'max_short_mm': 62.1645, 'phantom_cells': 0, 'max_phantom_mm': 3.5486}.

- #1 at [27, 92]: 5824 cells, 1506.059 cm³ deficit, accepted, 1 hulls.
- #2 at [29, 149]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #3 at [218, 143]: 4 cells, 2.079 cm³ deficit, no 3x3, 0 hulls.
- #4 at [219, 114]: 45 cells, 36.654 cm³ deficit, no 3x3, 0 hulls.
- #5 at [223, 90]: 4950 cells, 1534.530 cm³ deficit, accepted, 1 hulls.
- #6 at [388, 117]: 4 cells, 0.450 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 3 residual horizontal events. Final proxy: 58 convex pieces. No motion or articulation claimed.
