# ABO B082VKTV1P: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

29 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 29 → 29 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.5424752 of 14.5424752 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 29 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/12 patches, 0 hulls; skipped 0 without a hit and 52 with d>80 mm. Before {'missing': 0, 'short_cells': 30789, 'max_short_mm': 156.7985, 'phantom_cells': 0, 'max_phantom_mm': 3.7267}; after {'missing': 0, 'short_cells': 30789, 'max_short_mm': 156.7985, 'phantom_cells': 0, 'max_phantom_mm': 3.7267}.

- #1 at [75, 42]: 30660 cells, 7664.279 cm³ deficit, remaining budget, 0 hulls.
- #2 at [76, 339]: 46 cells, 6.298 cm³ deficit, no 3x3, 0 hulls.
- #3 at [79, 337]: 1 cells, 0.159 cm³ deficit, no 3x3, 0 hulls.
- #4 at [81, 44]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #5 at [81, 198]: 4 cells, 0.669 cm³ deficit, no 3x3, 0 hulls.
- #6 at [83, 201]: 1 cells, 0.155 cm³ deficit, no 3x3, 0 hulls.
- #7 at [84, 202]: 2 cells, 0.299 cm³ deficit, no 3x3, 0 hulls.
- #8 at [86, 168]: 2 cells, 0.351 cm³ deficit, no 3x3, 0 hulls.
- #9 at [203, 190]: 3 cells, 0.890 cm³ deficit, no 3x3, 0 hulls.
- #10 at [206, 44]: 13 cells, 1.947 cm³ deficit, no 3x3, 0 hulls.
- #11 at [207, 336]: 1 cells, 0.261 cm³ deficit, no 3x3, 0 hulls.
- #12 at [209, 290]: 3 cells, 0.485 cm³ deficit, no 3x3, 0 hulls.
back: 0/0 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 0, 'max_short_mm': 0, 'phantom_cells': 8, 'max_phantom_mm': 39.7387}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 0, 'phantom_cells': 8, 'max_phantom_mm': 39.7387}.



## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 29 convex pieces. No motion or articulation claimed.
