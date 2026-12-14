# ABO B07P6JTVZV: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 15 → 15 (budget 64). Lost through-rays and signed premature hits: 9 → 9. Baseline covered scan area 6.1048435 of 6.1048435 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 15 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/7 patches, 6 hulls; skipped 0 without a hit and 1 with d>80 mm. Before {'missing': 0, 'short_cells': 1916, 'max_short_mm': 85.5711, 'phantom_cells': 2111, 'max_phantom_mm': 18.9976}; after {'missing': 0, 'short_cells': 8, 'max_short_mm': 85.5711, 'phantom_cells': 2111, 'max_phantom_mm': 18.9976}.

- #1 at [81, 27]: 7 cells, 2.950 cm³ deficit, no 3x3, 0 hulls.
- #2 at [88, 115]: 389 cells, 48.171 cm³ deficit, accepted, 1 hulls.
- #3 at [89, 28]: 103 cells, 11.976 cm³ deficit, accepted, 1 hulls.
- #4 at [122, 25]: 135 cells, 37.083 cm³ deficit, accepted, 1 hulls.
- #5 at [130, 132]: 117 cells, 13.964 cm³ deficit, accepted, 1 hulls.
- #6 at [151, 42]: 1130 cells, 285.831 cm³ deficit, accepted, 1 hulls.
- #7 at [156, 135]: 34 cells, 15.575 cm³ deficit, accepted, 1 hulls.
back: 1/3 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3340, 'max_short_mm': 20.4911, 'phantom_cells': 221, 'max_phantom_mm': 23.9452}; after {'missing': 0, 'short_cells': 20, 'max_short_mm': 20.4911, 'phantom_cells': 261, 'max_phantom_mm': 23.9452}.

- #1 at [27, 102]: 3320 cells, 793.566 cm³ deficit, accepted, 7 hulls.
- #2 at [114, 176]: 16 cells, 4.227 cm³ deficit, no 3x3, 0 hulls.
- #3 at [127, 177]: 4 cells, 0.539 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 9 residual horizontal events. Final proxy: 28 convex pieces. No motion or articulation claimed.
