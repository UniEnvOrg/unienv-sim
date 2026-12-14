# ABO B07P7NWJ39: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 12.9914081 of 12.9914081 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/14 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 389, 'max_short_mm': 24.5049, 'phantom_cells': 10433, 'max_phantom_mm': 22.9799}; after {'missing': 0, 'short_cells': 97, 'max_short_mm': 24.5049, 'phantom_cells': 10433, 'max_phantom_mm': 22.9799}.

- #1 at [69, 185]: 1 cells, 0.613 cm³ deficit, no 3x3, 0 hulls.
- #2 at [69, 189]: 1 cells, 0.505 cm³ deficit, no 3x3, 0 hulls.
- #3 at [73, 176]: 3 cells, 0.421 cm³ deficit, no 3x3, 0 hulls.
- #4 at [73, 196]: 3 cells, 0.384 cm³ deficit, no 3x3, 0 hulls.
- #5 at [79, 68]: 177 cells, 21.707 cm³ deficit, accepted, 1 hulls.
- #6 at [80, 102]: 57 cells, 6.719 cm³ deficit, accepted, 1 hulls.
- #7 at [82, 136]: 24 cells, 2.555 cm³ deficit, accepted, 1 hulls.
- #8 at [93, 103]: 34 cells, 3.612 cm³ deficit, accepted, 1 hulls.
- #9 at [178, 305]: 11 cells, 1.289 cm³ deficit, no 3x3, 0 hulls.
- #10 at [179, 181]: 6 cells, 0.663 cm³ deficit, no 3x3, 0 hulls.
- #11 at [179, 188]: 8 cells, 0.881 cm³ deficit, no 3x3, 0 hulls.
- #12 at [179, 212]: 17 cells, 1.888 cm³ deficit, no 3x3, 0 hulls.
- #13 at [179, 239]: 26 cells, 3.211 cm³ deficit, no 3x3, 0 hulls.
- #14 at [179, 274]: 21 cells, 2.389 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 3 hulls; skipped 20 without a hit and 13 with d>80 mm. Before {'missing': 20, 'short_cells': 8810, 'max_short_mm': 200.8484, 'phantom_cells': 0, 'max_phantom_mm': 1.6713}; after {'missing': 20, 'short_cells': 16, 'max_short_mm': 200.8484, 'phantom_cells': 0, 'max_phantom_mm': 1.6713}.

- #1 at [30, 93]: 4736 cells, 1512.562 cm³ deficit, accepted, 2 hulls.
- #2 at [189, 93]: 4058 cells, 1525.333 cm³ deficit, accepted, 1 hulls.
- #3 at [189, 142]: 3 cells, 1.508 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 55 convex pieces. No motion or articulation claimed.
