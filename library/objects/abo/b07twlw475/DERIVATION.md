# ABO B07TWLW475: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 27 → 27 (budget 64). Lost through-rays and signed premature hits: 11 → 11. Baseline covered scan area 1.7740973 of 1.7742706 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 27 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/3 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 134, 'max_short_mm': 37.402, 'phantom_cells': 4258, 'max_phantom_mm': 61.4208}; after {'missing': 0, 'short_cells': 134, 'max_short_mm': 37.402, 'phantom_cells': 4258, 'max_phantom_mm': 61.4208}.

- #1 at [32, 88]: 5 cells, 0.599 cm³ deficit, no 3x3, 0 hulls.
- #2 at [87, 3]: 17 cells, 3.012 cm³ deficit, no 3x3, 0 hulls.
- #3 at [96, 18]: 112 cells, 38.745 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 7 without a hit and 0 with d>80 mm. Before {'missing': 7, 'short_cells': 30, 'max_short_mm': 8.243, 'phantom_cells': 771, 'max_phantom_mm': 24.5292}; after {'missing': 7, 'short_cells': 30, 'max_short_mm': 8.243, 'phantom_cells': 771, 'max_phantom_mm': 24.5292}.

- #1 at [5, 205]: 20 cells, 2.543 cm³ deficit, no 3x3, 0 hulls.
- #2 at [85, 206]: 3 cells, 0.383 cm³ deficit, no 3x3, 0 hulls.
- #3 at [89, 206]: 7 cells, 1.110 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 11 residual horizontal events. Final proxy: 27 convex pieces. No motion or articulation claimed.
