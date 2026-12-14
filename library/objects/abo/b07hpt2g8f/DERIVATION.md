# ABO B07HPT2G8F: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

17 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 17 → 17 (budget 64). Lost through-rays and signed premature hits: 6 → 6. Baseline covered scan area 17.4985526 of 17.4985526 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 17 unchanged existing pieces + 26 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/7 patches, 22 hulls; skipped 17 without a hit and 99 with d>80 mm. Before {'missing': 17, 'short_cells': 29065, 'max_short_mm': 207.0078, 'phantom_cells': 0, 'max_phantom_mm': 0.0671}; after {'missing': 17, 'short_cells': 86, 'max_short_mm': 110.5575, 'phantom_cells': 0, 'max_phantom_mm': 3.7817}.

- #1 at [73, 209]: 1 cells, 1.968 cm³ deficit, no 3x3, 0 hulls.
- #2 at [76, 54]: 28436 cells, 7153.615 cm³ deficit, accepted, 19 hulls.
- #3 at [80, 189]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #4 at [81, 187]: 2 cells, 0.252 cm³ deficit, no 3x3, 0 hulls.
- #5 at [149, 157]: 395 cells, 47.871 cm³ deficit, accepted, 1 hulls.
- #6 at [153, 91]: 37 cells, 3.872 cm³ deficit, accepted, 1 hulls.
- #7 at [198, 51]: 94 cells, 65.045 cm³ deficit, accepted, 1 hulls.
back: 1/1 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 8286, 'max_short_mm': 35.211, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.5066, 'phantom_cells': 0, 'max_phantom_mm': 2.0647}.

- #1 at [52, 111]: 8286 cells, 3241.797 cm³ deficit, accepted, 4 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 6 residual horizontal events. Final proxy: 43 convex pieces. No motion or articulation claimed.
