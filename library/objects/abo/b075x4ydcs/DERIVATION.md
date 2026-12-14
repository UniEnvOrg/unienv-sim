# ABO B075X4YDCS: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 32 → 32. Baseline covered scan area 5.5380358 of 5.5380358 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/11 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 835, 'max_short_mm': 13.4056, 'phantom_cells': 1443, 'max_phantom_mm': 54.7447}; after {'missing': 0, 'short_cells': 581, 'max_short_mm': 13.4056, 'phantom_cells': 1443, 'max_phantom_mm': 54.7447}.

- #1 at [67, 21]: 213 cells, 33.034 cm³ deficit, remaining budget, 0 hulls.
- #2 at [68, 130]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #3 at [69, 27]: 1 cells, 0.142 cm³ deficit, no 3x3, 0 hulls.
- #4 at [87, 131]: 95 cells, 13.481 cm³ deficit, no 3x3, 0 hulls.
- #5 at [153, 5]: 110 cells, 16.548 cm³ deficit, remaining budget, 0 hulls.
- #6 at [153, 137]: 125 cells, 18.765 cm³ deficit, remaining budget, 0 hulls.
- #7 at [159, 16]: 9 cells, 1.001 cm³ deficit, no 3x3, 0 hulls.
- #8 at [159, 147]: 16 cells, 2.133 cm³ deficit, no 3x3, 0 hulls.
- #9 at [160, 3]: 5 cells, 0.675 cm³ deficit, no 3x3, 0 hulls.
- #10 at [163, 133]: 6 cells, 1.103 cm³ deficit, no 3x3, 0 hulls.
- #11 at [167, 26]: 254 cells, 37.308 cm³ deficit, accepted, 1 hulls.
back: 2/5 patches, 15 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 8892, 'max_short_mm': 54.0119, 'phantom_cells': 170, 'max_phantom_mm': 27.8989}; after {'missing': 0, 'short_cells': 14, 'max_short_mm': 9.4588, 'phantom_cells': 170, 'max_phantom_mm': 27.8989}.

- #1 at [21, 106]: 8355 cells, 3924.542 cm³ deficit, accepted, 14 hulls.
- #2 at [127, 110]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #3 at [133, 189]: 13 cells, 1.943 cm³ deficit, no 3x3, 0 hulls.
- #4 at [135, 191]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #5 at [137, 143]: 522 cells, 71.290 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 32 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
