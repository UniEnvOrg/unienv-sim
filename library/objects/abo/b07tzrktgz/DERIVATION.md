# ABO B07TZRKTGZ: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 2.0262997 of 2.0266173 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/17 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 610, 'max_short_mm': 45.1235, 'phantom_cells': 729, 'max_phantom_mm': 67.0359}; after {'missing': 0, 'short_cells': 145, 'max_short_mm': 45.1235, 'phantom_cells': 729, 'max_phantom_mm': 67.0359}.

- #1 at [33, 3]: 12 cells, 2.054 cm³ deficit, no 3x3, 0 hulls.
- #2 at [33, 89]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #3 at [38, 50]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #4 at [40, 86]: 15 cells, 2.864 cm³ deficit, accepted, 1 hulls.
- #5 at [41, 3]: 16 cells, 2.759 cm³ deficit, accepted, 1 hulls.
- #6 at [42, 17]: 34 cells, 4.064 cm³ deficit, accepted, 1 hulls.
- #7 at [42, 71]: 25 cells, 2.876 cm³ deficit, accepted, 1 hulls.
- #8 at [46, 79]: 3 cells, 0.322 cm³ deficit, no 3x3, 0 hulls.
- #9 at [50, 77]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #10 at [51, 80]: 250 cells, 54.460 cm³ deficit, accepted, 1 hulls.
- #11 at [52, 5]: 107 cells, 36.697 cm³ deficit, accepted, 2 hulls.
- #12 at [71, 90]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #13 at [84, 4]: 5 cells, 3.461 cm³ deficit, no 3x3, 0 hulls.
- #14 at [88, 1]: 6 cells, 1.336 cm³ deficit, no 3x3, 0 hulls.
- #15 at [96, 20]: 18 cells, 1.840 cm³ deficit, accepted, 1 hulls.
- #16 at [98, 3]: 6 cells, 0.894 cm³ deficit, no 3x3, 0 hulls.
- #17 at [107, 10]: 108 cells, 17.467 cm³ deficit, no 3x3, 0 hulls.
back: 3/7 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 748, 'max_short_mm': 9.203, 'phantom_cells': 690, 'max_phantom_mm': 12.3452}; after {'missing': 0, 'short_cells': 47, 'max_short_mm': 8.4446, 'phantom_cells': 690, 'max_phantom_mm': 12.3452}.

- #1 at [2, 192]: 35 cells, 5.084 cm³ deficit, no 3x3, 0 hulls.
- #2 at [4, 216]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #3 at [6, 215]: 39 cells, 4.750 cm³ deficit, accepted, 1 hulls.
- #4 at [8, 188]: 627 cells, 85.103 cm³ deficit, accepted, 1 hulls.
- #5 at [70, 212]: 10 cells, 1.050 cm³ deficit, no 3x3, 0 hulls.
- #6 at [87, 199]: 35 cells, 4.493 cm³ deficit, accepted, 1 hulls.
- #7 at [90, 173]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 59 convex pieces. No motion or articulation claimed.
