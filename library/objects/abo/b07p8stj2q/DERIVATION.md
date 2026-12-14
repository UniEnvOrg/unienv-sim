# ABO B07P8STJ2Q: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 14.9312667 of 14.9312667 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/16 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 438, 'max_short_mm': 33.7822, 'phantom_cells': 7964, 'max_phantom_mm': 19.0628}; after {'missing': 0, 'short_cells': 85, 'max_short_mm': 33.7822, 'phantom_cells': 7964, 'max_phantom_mm': 19.0628}.

- #1 at [68, 220]: 2 cells, 1.686 cm³ deficit, no 3x3, 0 hulls.
- #2 at [70, 222]: 1 cells, 0.159 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 223]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #4 at [81, 68]: 166 cells, 21.647 cm³ deficit, accepted, 1 hulls.
- #5 at [82, 102]: 110 cells, 13.447 cm³ deficit, accepted, 1 hulls.
- #6 at [83, 136]: 63 cells, 7.152 cm³ deficit, accepted, 1 hulls.
- #7 at [85, 170]: 14 cells, 1.465 cm³ deficit, accepted, 1 hulls.
- #8 at [90, 171]: 3 cells, 0.307 cm³ deficit, no 3x3, 0 hulls.
- #9 at [179, 213]: 17 cells, 1.923 cm³ deficit, no 3x3, 0 hulls.
- #10 at [179, 246]: 7 cells, 0.746 cm³ deficit, no 3x3, 0 hulls.
- #11 at [179, 254]: 5 cells, 0.529 cm³ deficit, no 3x3, 0 hulls.
- #12 at [179, 276]: 19 cells, 2.179 cm³ deficit, no 3x3, 0 hulls.
- #13 at [179, 313]: 5 cells, 0.528 cm³ deficit, no 3x3, 0 hulls.
- #14 at [179, 319]: 5 cells, 0.532 cm³ deficit, no 3x3, 0 hulls.
- #15 at [179, 342]: 14 cells, 1.575 cm³ deficit, no 3x3, 0 hulls.
- #16 at [179, 374]: 6 cells, 0.667 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 9647, 'max_short_mm': 44.0951, 'phantom_cells': 12, 'max_phantom_mm': 5.2104}; after {'missing': 0, 'short_cells': 9, 'max_short_mm': 40.2437, 'phantom_cells': 18, 'max_phantom_mm': 5.2104}.

- #1 at [59, 93]: 4864 cells, 1309.873 cm³ deficit, accepted, 5 hulls.
- #2 at [221, 100]: 2 cells, 1.228 cm³ deficit, no 3x3, 0 hulls.
- #3 at [221, 93]: 4773 cells, 1294.798 cm³ deficit, accepted, 2 hulls.
- #4 at [222, 141]: 4 cells, 3.875 cm³ deficit, no 3x3, 0 hulls.
- #5 at [224, 144]: 4 cells, 0.458 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 5 residual horizontal events. Final proxy: 59 convex pieces. No motion or articulation claimed.
