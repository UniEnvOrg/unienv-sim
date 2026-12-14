# ABO B07JY2XNG6: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 6.4414834 of 6.8181587 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/2 patches, 14 hulls; skipped 1 without a hit and 39 with d>80 mm. Before {'missing': 1, 'short_cells': 11055, 'max_short_mm': 142.0681, 'phantom_cells': 0, 'max_phantom_mm': 2.0612}; after {'missing': 1, 'short_cells': 40, 'max_short_mm': 142.0681, 'phantom_cells': 0, 'max_phantom_mm': 3.841}.

- #1 at [52, 37]: 11015 cells, 1925.370 cm³ deficit, accepted, 14 hulls.
- #2 at [174, 153]: 1 cells, 0.139 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 8167, 'max_short_mm': 40.1196, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 906, 'max_short_mm': 7.5031, 'phantom_cells': 0, 'max_phantom_mm': 2.7072}.

- #1 at [34, 115]: 583 cells, 80.214 cm³ deficit, remaining budget, 0 hulls.
- #2 at [34, 147]: 6664 cells, 1810.746 cm³ deficit, accepted, 1 hulls.
- #3 at [64, 119]: 323 cells, 35.778 cm³ deficit, remaining budget, 0 hulls.
- #4 at [129, 115]: 597 cells, 81.785 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
