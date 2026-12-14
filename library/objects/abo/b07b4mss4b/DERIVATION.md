# ABO B07B4MSS4B: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

43 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 43 → 43 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 16.0325458 of 16.0325458 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 43 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/12 patches, 16 hulls; skipped 0 without a hit and 217 with d>80 mm. Before {'missing': 0, 'short_cells': 34463, 'max_short_mm': 248.8567, 'phantom_cells': 0, 'max_phantom_mm': 1.1086}; after {'missing': 0, 'short_cells': 586, 'max_short_mm': 248.8567, 'phantom_cells': 0, 'max_phantom_mm': 3.6812}.

- #1 at [70, 237]: 1 cells, 0.982 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 24]: 25616 cells, 6282.173 cm³ deficit, accepted, 15 hulls.
- #3 at [75, 269]: 8215 cells, 2087.216 cm³ deficit, accepted, 1 hulls.
- #4 at [121, 293]: 232 cells, 25.416 cm³ deficit, remaining budget, 0 hulls.
- #5 at [125, 271]: 133 cells, 15.134 cm³ deficit, remaining budget, 0 hulls.
- #6 at [167, 222]: 19 cells, 2.003 cm³ deficit, remaining budget, 0 hulls.
- #7 at [172, 449]: 4 cells, 0.417 cm³ deficit, no 3x3, 0 hulls.
- #8 at [177, 405]: 16 cells, 1.671 cm³ deficit, no 3x3, 0 hulls.
- #9 at [180, 449]: 3 cells, 1.934 cm³ deficit, no 3x3, 0 hulls.
- #10 at [185, 28]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #11 at [186, 33]: 3 cells, 0.504 cm³ deficit, no 3x3, 0 hulls.
- #12 at [186, 254]: 3 cells, 3.029 cm³ deficit, no 3x3, 0 hulls.
back: 1/6 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 11789, 'max_short_mm': 62.1111, 'phantom_cells': 47, 'max_phantom_mm': 112.4717}; after {'missing': 0, 'short_cells': 85, 'max_short_mm': 10.9478, 'phantom_cells': 49, 'max_phantom_mm': 112.4717}.

- #1 at [22, 125]: 11704 cells, 3526.272 cm³ deficit, accepted, 5 hulls.
- #2 at [26, 187]: 44 cells, 8.462 cm³ deficit, no 3x3, 0 hulls.
- #3 at [177, 191]: 16 cells, 2.519 cm³ deficit, no 3x3, 0 hulls.
- #4 at [224, 192]: 2 cells, 0.300 cm³ deficit, no 3x3, 0 hulls.
- #5 at [435, 186]: 21 cells, 2.495 cm³ deficit, remaining budget, 0 hulls.
- #6 at [446, 186]: 2 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 1 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
