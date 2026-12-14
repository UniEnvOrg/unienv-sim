# ABO B075X4F3PL: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 13.4275950 of 13.4275950 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/6 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 730, 'max_short_mm': 70.0647, 'phantom_cells': 10717, 'max_phantom_mm': 9.5706}; after {'missing': 0, 'short_cells': 12, 'max_short_mm': 16.2336, 'phantom_cells': 10717, 'max_phantom_mm': 9.5706}.

- #1 at [71, 33]: 2 cells, 0.257 cm³ deficit, no 3x3, 0 hulls.
- #2 at [71, 349]: 2 cells, 0.262 cm³ deficit, no 3x3, 0 hulls.
- #3 at [143, 28]: 574 cells, 107.802 cm³ deficit, accepted, 1 hulls.
- #4 at [175, 355]: 8 cells, 2.196 cm³ deficit, no 3x3, 0 hulls.
- #5 at [178, 142]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #6 at [179, 297]: 143 cells, 18.482 cm³ deficit, accepted, 1 hulls.
back: 2/3 patches, 3 hulls; skipped 22 without a hit and 0 with d>80 mm. Before {'missing': 22, 'short_cells': 9157, 'max_short_mm': 21.7221, 'phantom_cells': 9, 'max_phantom_mm': 6.2712}; after {'missing': 22, 'short_cells': 3, 'max_short_mm': 4.116, 'phantom_cells': 9, 'max_phantom_mm': 6.2712}.

- #1 at [30, 98]: 4485 cells, 1083.517 cm³ deficit, accepted, 2 hulls.
- #2 at [194, 98]: 4669 cells, 1411.285 cm³ deficit, accepted, 1 hulls.
- #3 at [212, 160]: 3 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 53 convex pieces. No motion or articulation claimed.
