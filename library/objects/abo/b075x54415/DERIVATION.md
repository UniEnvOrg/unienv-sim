# ABO B075X54415: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 25 → 25. Baseline covered scan area 8.0273680 of 8.0273680 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/20 patches, 7 hulls; skipped 0 without a hit and 9 with d>80 mm. Before {'missing': 0, 'short_cells': 588, 'max_short_mm': 186.8153, 'phantom_cells': 1576, 'max_phantom_mm': 147.2958}; after {'missing': 0, 'short_cells': 153, 'max_short_mm': 186.8153, 'phantom_cells': 1576, 'max_phantom_mm': 147.2958}.

- #1 at [61, 23]: 40 cells, 5.087 cm³ deficit, accepted, 1 hulls.
- #2 at [61, 225]: 34 cells, 5.420 cm³ deficit, no 3x3, 0 hulls.
- #3 at [66, 33]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #4 at [66, 217]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #5 at [67, 39]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.
- #6 at [67, 214]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.
- #7 at [88, 226]: 51 cells, 10.339 cm³ deficit, no 3x3, 0 hulls.
- #8 at [91, 21]: 117 cells, 24.663 cm³ deficit, accepted, 1 hulls.
- #9 at [141, 223]: 64 cells, 10.703 cm³ deficit, accepted, 1 hulls.
- #10 at [153, 26]: 6 cells, 0.629 cm³ deficit, no 3x3, 0 hulls.
- #11 at [158, 3]: 15 cells, 2.649 cm³ deficit, no 3x3, 0 hulls.
- #12 at [159, 229]: 5 cells, 0.741 cm³ deficit, no 3x3, 0 hulls.
- #13 at [160, 18]: 6 cells, 0.846 cm³ deficit, no 3x3, 0 hulls.
- #14 at [162, 26]: 15 cells, 1.565 cm³ deficit, no 3x3, 0 hulls.
- #15 at [164, 6]: 48 cells, 10.571 cm³ deficit, accepted, 1 hulls.
- #16 at [164, 244]: 3 cells, 0.329 cm³ deficit, no 3x3, 0 hulls.
- #17 at [166, 230]: 5 cells, 0.620 cm³ deficit, no 3x3, 0 hulls.
- #18 at [166, 234]: 22 cells, 4.518 cm³ deficit, accepted, 1 hulls.
- #19 at [168, 184]: 86 cells, 10.770 cm³ deficit, accepted, 1 hulls.
- #20 at [169, 30]: 58 cells, 6.887 cm³ deficit, accepted, 1 hulls.
back: 1/1 patches, 7 hulls; skipped 98 without a hit and 1 with d>80 mm. Before {'missing': 98, 'short_cells': 13781, 'max_short_mm': 80.51, 'phantom_cells': 191, 'max_phantom_mm': 52.2878}; after {'missing': 98, 'short_cells': 1, 'max_short_mm': 80.51, 'phantom_cells': 191, 'max_phantom_mm': 52.2878}.

- #1 at [20, 106]: 13780 cells, 7466.090 cm³ deficit, accepted, 7 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 25 residual horizontal events. Final proxy: 62 convex pieces. No motion or articulation claimed.
