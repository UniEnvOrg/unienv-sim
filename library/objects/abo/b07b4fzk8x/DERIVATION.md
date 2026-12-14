# ABO B07B4FZK8X: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

21 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 21 → 21 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 11.2431829 of 11.2431829 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 21 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/13 patches, 6 hulls; skipped 0 without a hit and 17 with d>80 mm. Before {'missing': 0, 'short_cells': 11603, 'max_short_mm': 156.4041, 'phantom_cells': 0, 'max_phantom_mm': 3.2178}; after {'missing': 0, 'short_cells': 428, 'max_short_mm': 156.4041, 'phantom_cells': 0, 'max_phantom_mm': 3.2178}.

- #1 at [51, 168]: 1 cells, 1.573 cm³ deficit, no 3x3, 0 hulls.
- #2 at [54, 167]: 167 cells, 74.358 cm³ deficit, no 3x3, 0 hulls.
- #3 at [58, 31]: 221 cells, 25.410 cm³ deficit, accepted, 1 hulls.
- #4 at [59, 175]: 314 cells, 37.853 cm³ deficit, accepted, 1 hulls.
- #5 at [60, 182]: 5976 cells, 842.862 cm³ deficit, accepted, 1 hulls.
- #6 at [65, 126]: 1370 cells, 164.380 cm³ deficit, accepted, 1 hulls.
- #7 at [73, 36]: 2982 cells, 396.898 cm³ deficit, accepted, 1 hulls.
- #8 at [152, 310]: 2 cells, 0.359 cm³ deficit, no 3x3, 0 hulls.
- #9 at [155, 24]: 2 cells, 0.368 cm³ deficit, no 3x3, 0 hulls.
- #10 at [159, 191]: 317 cells, 34.982 cm³ deficit, accepted, 1 hulls.
- #11 at [164, 23]: 2 cells, 0.209 cm³ deficit, no 3x3, 0 hulls.
- #12 at [170, 65]: 116 cells, 46.965 cm³ deficit, no 3x3, 0 hulls.
- #13 at [170, 214]: 116 cells, 39.795 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2692, 'max_short_mm': 22.876, 'phantom_cells': 0, 'max_phantom_mm': 0.3862}; after {'missing': 0, 'short_cells': 9, 'max_short_mm': 14.1613, 'phantom_cells': 0, 'max_phantom_mm': 3.0098}.

- #1 at [21, 112]: 2683 cells, 736.221 cm³ deficit, accepted, 1 hulls.
- #2 at [21, 155]: 5 cells, 0.885 cm³ deficit, no 3x3, 0 hulls.
- #3 at [164, 116]: 4 cells, 1.400 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 2 residual horizontal events. Final proxy: 28 convex pieces. No motion or articulation claimed.
