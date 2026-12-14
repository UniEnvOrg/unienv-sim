# ABO B075X5441V: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 25 → 25. Baseline covered scan area 7.9767321 of 7.9767321 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/18 patches, 5 hulls; skipped 0 without a hit and 41 with d>80 mm. Before {'missing': 0, 'short_cells': 632, 'max_short_mm': 183.8707, 'phantom_cells': 1547, 'max_phantom_mm': 60.2783}; after {'missing': 0, 'short_cells': 412, 'max_short_mm': 183.8707, 'phantom_cells': 1547, 'max_phantom_mm': 60.2783}.

- #1 at [65, 208]: 8 cells, 1.239 cm³ deficit, no 3x3, 0 hulls.
- #2 at [67, 22]: 24 cells, 9.138 cm³ deficit, no 3x3, 0 hulls.
- #3 at [67, 205]: 2 cells, 0.239 cm³ deficit, no 3x3, 0 hulls.
- #4 at [67, 225]: 86 cells, 31.093 cm³ deficit, no 3x3, 0 hulls.
- #5 at [74, 221]: 3 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.
- #6 at [81, 21]: 142 cells, 66.128 cm³ deficit, no feasible cut, 0 hulls.
- #7 at [138, 221]: 77 cells, 23.341 cm³ deficit, accepted, 1 hulls.
- #8 at [156, 26]: 19 cells, 2.011 cm³ deficit, accepted, 1 hulls.
- #9 at [158, 3]: 15 cells, 2.675 cm³ deficit, no 3x3, 0 hulls.
- #10 at [158, 229]: 6 cells, 0.850 cm³ deficit, no 3x3, 0 hulls.
- #11 at [160, 18]: 6 cells, 0.843 cm³ deficit, no 3x3, 0 hulls.
- #12 at [162, 232]: 16 cells, 1.862 cm³ deficit, accepted, 1 hulls.
- #13 at [164, 6]: 47 cells, 9.121 cm³ deficit, accepted, 1 hulls.
- #14 at [164, 244]: 2 cells, 0.225 cm³ deficit, no 3x3, 0 hulls.
- #15 at [166, 34]: 61 cells, 9.825 cm³ deficit, accepted, 1 hulls.
- #16 at [167, 160]: 66 cells, 35.779 cm³ deficit, no 3x3, 0 hulls.
- #17 at [168, 30]: 4 cells, 0.575 cm³ deficit, no 3x3, 0 hulls.
- #18 at [169, 235]: 7 cells, 1.011 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 7 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 13851, 'max_short_mm': 62.4703, 'phantom_cells': 259, 'max_phantom_mm': 47.2232}; after {'missing': 5, 'short_cells': 19, 'max_short_mm': 12.7812, 'phantom_cells': 259, 'max_phantom_mm': 47.2232}.

- #1 at [6, 198]: 36 cells, 4.781 cm³ deficit, accepted, 1 hulls.
- #2 at [21, 106]: 13723 cells, 7875.382 cm³ deficit, accepted, 5 hulls.
- #3 at [233, 192]: 73 cells, 9.609 cm³ deficit, accepted, 1 hulls.
- #4 at [244, 180]: 19 cells, 4.169 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 25 residual horizontal events. Final proxy: 60 convex pieces. No motion or articulation claimed.
