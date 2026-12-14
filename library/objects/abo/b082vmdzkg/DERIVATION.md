# ABO B082VMDZKG: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 38 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 14 → 14. Baseline covered scan area 6.1295646 of 6.1295646 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/4 patches, 0 hulls; skipped 3 without a hit and 17 with d>80 mm. Before {'missing': 3, 'short_cells': 12954, 'max_short_mm': 179.5125, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 3, 'short_cells': 12954, 'max_short_mm': 179.5125, 'phantom_cells': 0, 'max_phantom_mm': 0}.

- #1 at [73, 33]: 2 cells, 3.490 cm³ deficit, no 3x3, 0 hulls.
- #2 at [73, 163]: 3 cells, 2.124 cm³ deficit, no 3x3, 0 hulls.
- #3 at [81, 23]: 12917 cells, 3020.723 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [190, 33]: 15 cells, 2.675 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1611, 'max_short_mm': 18.5956, 'phantom_cells': 133, 'max_phantom_mm': 9.7415}; after {'missing': 0, 'short_cells': 29, 'max_short_mm': 10.3277, 'phantom_cells': 133, 'max_phantom_mm': 9.7415}.

- #1 at [36, 125]: 1416 cells, 338.132 cm³ deficit, accepted, 2 hulls.
- #2 at [38, 177]: 1 cells, 0.191 cm³ deficit, no 3x3, 0 hulls.
- #3 at [39, 176]: 23 cells, 3.642 cm³ deficit, no 3x3, 0 hulls.
- #4 at [66, 177]: 5 cells, 0.901 cm³ deficit, no 3x3, 0 hulls.
- #5 at [148, 155]: 166 cells, 28.172 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 14 residual horizontal events. Final proxy: 51 convex pieces. No motion or articulation claimed.
