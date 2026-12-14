# ABO B075X5LXYJ: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 16 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 32 → 32 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 18.7779046 of 18.7779046 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 32 unchanged existing pieces + 32 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/19 patches, 30 hulls; skipped 0 without a hit and 147 with d>80 mm. Before {'missing': 0, 'short_cells': 37344, 'max_short_mm': 189.6463, 'phantom_cells': 1, 'max_phantom_mm': 129.447}; after {'missing': 0, 'short_cells': 519, 'max_short_mm': 189.6463, 'phantom_cells': 1, 'max_phantom_mm': 129.447}.

- #1 at [49, 2]: 128 cells, 28.611 cm³ deficit, no 3x3, 0 hulls.
- #2 at [49, 472]: 129 cells, 30.514 cm³ deficit, no 3x3, 0 hulls.
- #3 at [72, 443]: 38 cells, 4.691 cm³ deficit, no 3x3, 0 hulls.
- #4 at [73, 32]: 40 cells, 5.712 cm³ deficit, remaining budget, 0 hulls.
- #5 at [74, 40]: 36527 cells, 10674.259 cm³ deficit, accepted, 28 hulls.
- #6 at [74, 172]: 1 cells, 1.376 cm³ deficit, no 3x3, 0 hulls.
- #7 at [75, 438]: 1 cells, 1.193 cm³ deficit, no 3x3, 0 hulls.
- #8 at [89, 31]: 159 cells, 23.424 cm³ deficit, accepted, 1 hulls.
- #9 at [108, 442]: 133 cells, 20.278 cm³ deficit, accepted, 1 hulls.
- #10 at [156, 5]: 9 cells, 1.109 cm³ deficit, no 3x3, 0 hulls.
- #11 at [163, 471]: 3 cells, 0.564 cm³ deficit, no 3x3, 0 hulls.
- #12 at [177, 167]: 3 cells, 2.903 cm³ deficit, no 3x3, 0 hulls.
- #13 at [180, 299]: 2 cells, 1.031 cm³ deficit, no 3x3, 0 hulls.
- #14 at [182, 166]: 2 cells, 1.703 cm³ deficit, no 3x3, 0 hulls.
- #15 at [182, 295]: 8 cells, 1.056 cm³ deficit, no 3x3, 0 hulls.
- #16 at [182, 432]: 1 cells, 0.482 cm³ deficit, no 3x3, 0 hulls.
- #17 at [183, 429]: 6 cells, 0.820 cm³ deficit, no 3x3, 0 hulls.
- #18 at [188, 176]: 3 cells, 0.384 cm³ deficit, no 3x3, 0 hulls.
- #19 at [188, 309]: 4 cells, 0.614 cm³ deficit, no 3x3, 0 hulls.
back: 2/2 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 114, 'max_short_mm': 28.3712, 'phantom_cells': 0, 'max_phantom_mm': 1.912}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9605, 'phantom_cells': 0, 'max_phantom_mm': 1.912}.

- #1 at [428, 187]: 75 cells, 10.713 cm³ deficit, accepted, 1 hulls.
- #2 at [456, 176]: 39 cells, 14.186 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
