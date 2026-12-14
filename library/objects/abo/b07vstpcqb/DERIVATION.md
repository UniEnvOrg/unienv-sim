# ABO B07VSTPCQB: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.7457173 of 14.7541413 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 14 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 12/29 patches, 14 hulls; skipped 0 without a hit and 62 with d>80 mm. Before {'missing': 0, 'short_cells': 17426, 'max_short_mm': 155.5963, 'phantom_cells': 0, 'max_phantom_mm': 0.1269}; after {'missing': 0, 'short_cells': 186, 'max_short_mm': 145.573, 'phantom_cells': 0, 'max_phantom_mm': 3.5576}.

- #1 at [58, 32]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #2 at [58, 152]: 1065 cells, 266.898 cm³ deficit, accepted, 2 hulls.
- #3 at [58, 276]: 356 cells, 184.827 cm³ deficit, accepted, 2 hulls.
- #4 at [58, 280]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #5 at [59, 31]: 1069 cells, 144.839 cm³ deficit, accepted, 1 hulls.
- #6 at [59, 157]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #7 at [60, 158]: 2 cells, 0.260 cm³ deficit, no 3x3, 0 hulls.
- #8 at [60, 273]: 2 cells, 0.257 cm³ deficit, no 3x3, 0 hulls.
- #9 at [61, 147]: 2 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #10 at [61, 214]: 3707 cells, 459.528 cm³ deficit, accepted, 1 hulls.
- #11 at [64, 75]: 4731 cells, 672.193 cm³ deficit, accepted, 1 hulls.
- #12 at [66, 343]: 1824 cells, 205.110 cm³ deficit, accepted, 1 hulls.
- #13 at [71, 380]: 1185 cells, 161.790 cm³ deficit, accepted, 1 hulls.
- #14 at [105, 295]: 1690 cells, 200.622 cm³ deficit, accepted, 1 hulls.
- #15 at [106, 46]: 891 cells, 102.272 cm³ deficit, accepted, 1 hulls.
- #16 at [117, 171]: 440 cells, 48.960 cm³ deficit, accepted, 1 hulls.
- #17 at [121, 282]: 151 cells, 16.220 cm³ deficit, accepted, 1 hulls.
- #18 at [161, 46]: 72 cells, 7.819 cm³ deficit, accepted, 1 hulls.
- #19 at [164, 171]: 19 cells, 1.992 cm³ deficit, no 3x3, 0 hulls.
- #20 at [174, 33]: 5 cells, 0.515 cm³ deficit, no 3x3, 0 hulls.
- #21 at [174, 157]: 6 cells, 0.629 cm³ deficit, no 3x3, 0 hulls.
- #22 at [174, 282]: 5 cells, 0.531 cm³ deficit, no 3x3, 0 hulls.
- #23 at [175, 101]: 47 cells, 6.746 cm³ deficit, no 3x3, 0 hulls.
- #24 at [175, 228]: 44 cells, 6.409 cm³ deficit, no 3x3, 0 hulls.
- #25 at [175, 356]: 41 cells, 5.661 cm³ deficit, no 3x3, 0 hulls.
- #26 at [176, 36]: 1 cells, 0.465 cm³ deficit, no 3x3, 0 hulls.
- #27 at [176, 160]: 1 cells, 0.440 cm³ deficit, no 3x3, 0 hulls.
- #28 at [176, 272]: 1 cells, 0.386 cm³ deficit, no 3x3, 0 hulls.
- #29 at [176, 285]: 4 cells, 1.639 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3179, 'max_short_mm': 15.6805, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.1148, 'phantom_cells': 0, 'max_phantom_mm': 1.3024}.

- #1 at [156, 96]: 3179 cells, 639.960 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 29 convex pieces. No motion or articulation claimed.
