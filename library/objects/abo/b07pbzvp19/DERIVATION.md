# ABO B07PBZVP19: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 27 → 27 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 11.6366633 of 11.6429187 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 27 unchanged existing pieces + 25 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 11/12 patches, 12 hulls; skipped 14 without a hit and 59 with d>80 mm. Before {'missing': 14, 'short_cells': 21214, 'max_short_mm': 168.3558, 'phantom_cells': 160, 'max_phantom_mm': 107.0754}; after {'missing': 2, 'short_cells': 77, 'max_short_mm': 17.9855, 'phantom_cells': 160, 'max_phantom_mm': 107.0754}.

- #1 at [59, 28]: 3230 cells, 473.707 cm³ deficit, accepted, 1 hulls.
- #2 at [59, 332]: 2739 cells, 422.462 cm³ deficit, accepted, 1 hulls.
- #3 at [60, 147]: 3606 cells, 842.905 cm³ deficit, accepted, 2 hulls.
- #4 at [60, 206]: 3728 cells, 578.408 cm³ deficit, accepted, 1 hulls.
- #5 at [64, 250]: 1845 cells, 265.258 cm³ deficit, accepted, 1 hulls.
- #6 at [65, 88]: 1886 cells, 275.160 cm³ deficit, accepted, 1 hulls.
- #7 at [97, 26]: 77 cells, 21.974 cm³ deficit, no 3x3, 0 hulls.
- #8 at [128, 222]: 2064 cells, 289.991 cm³ deficit, accepted, 1 hulls.
- #9 at [129, 76]: 1579 cells, 220.571 cm³ deficit, accepted, 1 hulls.
- #10 at [160, 43]: 94 cells, 10.611 cm³ deficit, accepted, 1 hulls.
- #11 at [169, 338]: 151 cells, 19.744 cm³ deficit, accepted, 1 hulls.
- #12 at [170, 155]: 156 cells, 20.320 cm³ deficit, accepted, 1 hulls.
back: 10/11 patches, 13 hulls; skipped 5 without a hit and 124 with d>80 mm. Before {'missing': 5, 'short_cells': 4494, 'max_short_mm': 177.1199, 'phantom_cells': 4215, 'max_phantom_mm': 17.3881}; after {'missing': 5, 'short_cells': 175, 'max_short_mm': 177.1199, 'phantom_cells': 4215, 'max_phantom_mm': 17.3881}.

- #1 at [26, 102]: 591 cells, 208.784 cm³ deficit, accepted, 2 hulls.
- #2 at [36, 142]: 1340 cells, 205.853 cm³ deficit, accepted, 2 hulls.
- #3 at [160, 145]: 368 cells, 48.672 cm³ deficit, accepted, 1 hulls.
- #4 at [164, 165]: 51 cells, 6.836 cm³ deficit, no 3x3, 0 hulls.
- #5 at [206, 148]: 291 cells, 39.872 cm³ deficit, accepted, 1 hulls.
- #6 at [251, 151]: 258 cells, 37.754 cm³ deficit, accepted, 1 hulls.
- #7 at [271, 111]: 67 cells, 6.926 cm³ deficit, accepted, 1 hulls.
- #8 at [296, 156]: 280 cells, 43.148 cm³ deficit, accepted, 1 hulls.
- #9 at [303, 109]: 228 cells, 26.484 cm³ deficit, accepted, 1 hulls.
- #10 at [340, 108]: 197 cells, 24.400 cm³ deficit, accepted, 1 hulls.
- #11 at [340, 102]: 699 cells, 187.876 cm³ deficit, accepted, 2 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 4 residual horizontal events. Final proxy: 52 convex pieces. No motion or articulation claimed.
