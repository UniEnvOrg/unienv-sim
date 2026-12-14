# ABO B07P8SV586: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 15.7800328 of 15.7800328 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/25 patches, 16 hulls; skipped 0 without a hit and 135 with d>80 mm. Before {'missing': 0, 'short_cells': 24781, 'max_short_mm': 178.9662, 'phantom_cells': 575, 'max_phantom_mm': 38.939}; after {'missing': 0, 'short_cells': 4235, 'max_short_mm': 178.9662, 'phantom_cells': 825, 'max_phantom_mm': 38.939}.

- #1 at [81, 186]: 1 cells, 1.421 cm³ deficit, no 3x3, 0 hulls.
- #2 at [83, 324]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [84, 52]: 1 cells, 0.764 cm³ deficit, no 3x3, 0 hulls.
- #4 at [84, 323]: 1 cells, 1.448 cm³ deficit, no 3x3, 0 hulls.
- #5 at [88, 52]: 1 cells, 1.394 cm³ deficit, no 3x3, 0 hulls.
- #6 at [89, 8]: 16445 cells, 4175.929 cm³ deficit, accepted, 11 hulls.
- #7 at [90, 52]: 474 cells, 133.252 cm³ deficit, remaining budget, 0 hulls.
- #8 at [90, 211]: 1594 cells, 396.156 cm³ deficit, remaining budget, 0 hulls.
- #9 at [91, 72]: 1691 cells, 462.101 cm³ deficit, remaining budget, 0 hulls.
- #10 at [111, 86]: 1207 cells, 211.554 cm³ deficit, accepted, 1 hulls.
- #11 at [111, 224]: 1720 cells, 269.766 cm³ deficit, accepted, 1 hulls.
- #12 at [126, 309]: 186 cells, 22.821 cm³ deficit, accepted, 1 hulls.
- #13 at [127, 76]: 336 cells, 38.508 cm³ deficit, accepted, 1 hulls.
- #14 at [139, 298]: 3 cells, 0.302 cm³ deficit, no 3x3, 0 hulls.
- #15 at [149, 133]: 120 cells, 14.992 cm³ deficit, remaining budget, 0 hulls.
- #16 at [151, 279]: 50 cells, 5.602 cm³ deficit, remaining budget, 0 hulls.
- #17 at [152, 89]: 29 cells, 3.031 cm³ deficit, remaining budget, 0 hulls.
- #18 at [155, 200]: 152 cells, 17.694 cm³ deficit, remaining budget, 0 hulls.
- #19 at [183, 11]: 7 cells, 1.096 cm³ deficit, no 3x3, 0 hulls.
- #20 at [184, 353]: 24 cells, 2.942 cm³ deficit, remaining budget, 0 hulls.
- #21 at [185, 34]: 27 cells, 3.057 cm³ deficit, remaining budget, 0 hulls.
- #22 at [192, 336]: 558 cells, 97.075 cm³ deficit, accepted, 1 hulls.
- #23 at [195, 351]: 4 cells, 0.413 cm³ deficit, no 3x3, 0 hulls.
- #24 at [220, 37]: 10 cells, 1.040 cm³ deficit, no 3x3, 0 hulls.
- #25 at [224, 202]: 4 cells, 0.425 cm³ deficit, no 3x3, 0 hulls.
back: 0/2 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4872, 'max_short_mm': 46.3789, 'phantom_cells': 170, 'max_phantom_mm': 24.1463}; after {'missing': 0, 'short_cells': 4872, 'max_short_mm': 46.3789, 'phantom_cells': 170, 'max_phantom_mm': 24.1463}.

- #1 at [15, 128]: 4871 cells, 2198.446 cm³ deficit, remaining budget, 0 hulls.
- #2 at [26, 185]: 1 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
