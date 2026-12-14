# ABO B07BKKF8NW: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

13 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 13 → 13 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 11.8187282 of 11.8187282 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 13 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/1 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1, 'max_short_mm': 5.2949, 'phantom_cells': 24673, 'max_phantom_mm': 19.9724}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 5.2949, 'phantom_cells': 24673, 'max_phantom_mm': 19.9724}.

- #1 at [178, 27]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
back: 1/6 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4480, 'max_short_mm': 16.3211, 'phantom_cells': 0, 'max_phantom_mm': 3.1615}; after {'missing': 0, 'short_cells': 31, 'max_short_mm': 16.3211, 'phantom_cells': 0, 'max_phantom_mm': 3.1615}.

- #1 at [222, 99]: 9 cells, 0.959 cm³ deficit, no 3x3, 0 hulls.
- #2 at [222, 125]: 10 cells, 1.069 cm³ deficit, no 3x3, 0 hulls.
- #3 at [222, 147]: 2 cells, 0.521 cm³ deficit, no 3x3, 0 hulls.
- #4 at [225, 97]: 4449 cells, 1099.214 cm³ deficit, accepted, 1 hulls.
- #5 at [406, 109]: 9 cells, 0.932 cm³ deficit, no 3x3, 0 hulls.
- #6 at [411, 105]: 1 cells, 0.408 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 14 convex pieces. No motion or articulation claimed.
