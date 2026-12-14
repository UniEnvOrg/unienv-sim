# ABO B07VNL9S77: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.5377390 of 14.5462884 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 14 unchanged existing pieces + 17 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 11/22 patches, 14 hulls; skipped 0 without a hit and 70 with d>80 mm. Before {'missing': 0, 'short_cells': 17108, 'max_short_mm': 155.4354, 'phantom_cells': 0, 'max_phantom_mm': 2.6904}; after {'missing': 0, 'short_cells': 242, 'max_short_mm': 19.8485, 'phantom_cells': 2, 'max_phantom_mm': 4.9015}.

- #1 at [54, 269]: 532 cells, 191.371 cm³ deficit, accepted, 3 hulls.
- #2 at [56, 30]: 1005 cells, 133.622 cm³ deficit, accepted, 1 hulls.
- #3 at [56, 149]: 1046 cells, 261.068 cm³ deficit, accepted, 2 hulls.
- #4 at [56, 154]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #5 at [62, 73]: 4720 cells, 671.600 cm³ deficit, accepted, 1 hulls.
- #6 at [63, 210]: 3473 cells, 427.698 cm³ deficit, accepted, 1 hulls.
- #7 at [66, 336]: 1812 cells, 203.890 cm³ deficit, accepted, 1 hulls.
- #8 at [71, 373]: 1158 cells, 158.607 cm³ deficit, accepted, 1 hulls.
- #9 at [105, 289]: 1668 cells, 198.152 cm³ deficit, accepted, 1 hulls.
- #10 at [106, 45]: 876 cells, 100.703 cm³ deficit, accepted, 1 hulls.
- #11 at [116, 168]: 438 cells, 48.759 cm³ deficit, accepted, 1 hulls.
- #12 at [161, 45]: 72 cells, 7.822 cm³ deficit, accepted, 1 hulls.
- #13 at [164, 168]: 19 cells, 1.994 cm³ deficit, no 3x3, 0 hulls.
- #14 at [172, 391]: 7 cells, 1.063 cm³ deficit, no 3x3, 0 hulls.
- #15 at [174, 32]: 6 cells, 0.621 cm³ deficit, no 3x3, 0 hulls.
- #16 at [174, 154]: 6 cells, 0.629 cm³ deficit, no 3x3, 0 hulls.
- #17 at [174, 277]: 7 cells, 1.403 cm³ deficit, no 3x3, 0 hulls.
- #18 at [175, 74]: 90 cells, 26.507 cm³ deficit, no 3x3, 0 hulls.
- #19 at [175, 219]: 49 cells, 8.007 cm³ deficit, no 3x3, 0 hulls.
- #20 at [175, 342]: 48 cells, 7.879 cm³ deficit, no 3x3, 0 hulls.
- #21 at [176, 35]: 2 cells, 0.931 cm³ deficit, no 3x3, 0 hulls.
- #22 at [176, 297]: 3 cells, 1.150 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1746, 'max_short_mm': 25.3152, 'phantom_cells': 0, 'max_phantom_mm': 2.3879}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.0205, 'phantom_cells': 0, 'max_phantom_mm': 2.3879}.

- #1 at [153, 96]: 1176 cells, 229.586 cm³ deficit, accepted, 2 hulls.
- #2 at [165, 135]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #3 at [170, 132]: 569 cells, 76.291 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 31 convex pieces. No motion or articulation claimed.
