# ABO B0853KTNN8: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 32 → 32 (budget 64). Lost through-rays and signed premature hits: 6 → 6. Baseline covered scan area 1.2081221 of 1.2081221 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 32 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/11 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 924, 'max_short_mm': 13.6802, 'phantom_cells': 0, 'max_phantom_mm': 0.6048}; after {'missing': 0, 'short_cells': 108, 'max_short_mm': 13.6802, 'phantom_cells': 0, 'max_phantom_mm': 0.6048}.

- #1 at [37, 34]: 38 cells, 4.143 cm³ deficit, accepted, 1 hulls.
- #2 at [38, 4]: 4 cells, 0.825 cm³ deficit, no 3x3, 0 hulls.
- #3 at [38, 93]: 9 cells, 1.525 cm³ deficit, no 3x3, 0 hulls.
- #4 at [47, 4]: 6 cells, 1.110 cm³ deficit, no 3x3, 0 hulls.
- #5 at [68, 79]: 357 cells, 42.896 cm³ deficit, accepted, 1 hulls.
- #6 at [71, 4]: 57 cells, 6.065 cm³ deficit, accepted, 1 hulls.
- #7 at [89, 2]: 37 cells, 8.003 cm³ deficit, no 3x3, 0 hulls.
- #8 at [91, 11]: 364 cells, 43.643 cm³ deficit, accepted, 1 hulls.
- #9 at [99, 94]: 10 cells, 1.099 cm³ deficit, no 3x3, 0 hulls.
- #10 at [115, 4]: 2 cells, 0.282 cm³ deficit, no 3x3, 0 hulls.
- #11 at [115, 63]: 40 cells, 7.579 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 109, 'max_short_mm': 12.0796, 'phantom_cells': 1224, 'max_phantom_mm': 12.9399}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 11.908, 'phantom_cells': 1224, 'max_phantom_mm': 12.9399}.

- #1 at [2, 155]: 8 cells, 1.674 cm³ deficit, no 3x3, 0 hulls.
- #2 at [59, 164]: 3 cells, 0.348 cm³ deficit, no 3x3, 0 hulls.
- #3 at [82, 150]: 98 cells, 14.590 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 6 residual horizontal events. Final proxy: 37 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
