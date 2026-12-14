# ABO B07B4MF6P2: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 39 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 13.9996367 of 13.9996367 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/9 patches, 4 hulls; skipped 0 without a hit and 93 with d>80 mm. Before {'missing': 0, 'short_cells': 29862, 'max_short_mm': 180.4045, 'phantom_cells': 0, 'max_phantom_mm': 2.228}; after {'missing': 0, 'short_cells': 27194, 'max_short_mm': 180.4045, 'phantom_cells': 0, 'max_phantom_mm': 3.0021}.

- #1 at [70, 25]: 27092 cells, 6424.471 cm³ deficit, remaining budget, 0 hulls.
- #2 at [78, 246]: 165 cells, 19.806 cm³ deficit, accepted, 1 hulls.
- #3 at [121, 148]: 78 cells, 8.224 cm³ deficit, accepted, 1 hulls.
- #4 at [138, 176]: 40 cells, 4.411 cm³ deficit, accepted, 1 hulls.
- #5 at [157, 51]: 2385 cells, 729.014 cm³ deficit, accepted, 1 hulls.
- #6 at [165, 199]: 3 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #7 at [180, 30]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #8 at [180, 221]: 3 cells, 0.806 cm³ deficit, no 3x3, 0 hulls.
- #9 at [181, 36]: 2 cells, 0.260 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 3 hulls; skipped 15 without a hit and 0 with d>80 mm. Before {'missing': 15, 'short_cells': 5293, 'max_short_mm': 25.7799, 'phantom_cells': 0, 'max_phantom_mm': 1.1381}; after {'missing': 15, 'short_cells': 14, 'max_short_mm': 23.5907, 'phantom_cells': 0, 'max_phantom_mm': 3.9814}.

- #1 at [23, 133]: 124 cells, 44.835 cm³ deficit, accepted, 1 hulls.
- #2 at [26, 119]: 5155 cells, 1392.629 cm³ deficit, accepted, 2 hulls.
- #3 at [184, 184]: 12 cells, 1.823 cm³ deficit, no 3x3, 0 hulls.
- #4 at [210, 175]: 2 cells, 1.130 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 55 convex pieces. No motion or articulation claimed.
