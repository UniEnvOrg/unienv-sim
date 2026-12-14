# ABO B07TZQZ17B: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 2.0389634 of 2.0392809 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/18 patches, 10 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 713, 'max_short_mm': 49.8224, 'phantom_cells': 532, 'max_phantom_mm': 63.5533}; after {'missing': 0, 'short_cells': 138, 'max_short_mm': 49.8224, 'phantom_cells': 532, 'max_phantom_mm': 63.5533}.

- #1 at [31, 56]: 53 cells, 11.998 cm³ deficit, accepted, 2 hulls.
- #2 at [33, 3]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #3 at [34, 4]: 2 cells, 0.243 cm³ deficit, no 3x3, 0 hulls.
- #4 at [38, 46]: 6 cells, 0.646 cm³ deficit, no 3x3, 0 hulls.
- #5 at [39, 71]: 40 cells, 4.584 cm³ deficit, accepted, 1 hulls.
- #6 at [40, 86]: 15 cells, 2.911 cm³ deficit, accepted, 1 hulls.
- #7 at [41, 3]: 16 cells, 2.762 cm³ deficit, accepted, 1 hulls.
- #8 at [42, 17]: 39 cells, 4.715 cm³ deficit, accepted, 1 hulls.
- #9 at [45, 5]: 127 cells, 46.398 cm³ deficit, accepted, 1 hulls.
- #10 at [50, 77]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #11 at [51, 80]: 267 cells, 59.642 cm³ deficit, accepted, 2 hulls.
- #12 at [61, 6]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #13 at [61, 87]: 2 cells, 0.241 cm³ deficit, no 3x3, 0 hulls.
- #14 at [84, 4]: 5 cells, 3.696 cm³ deficit, no 3x3, 0 hulls.
- #15 at [88, 1]: 6 cells, 1.430 cm³ deficit, no 3x3, 0 hulls.
- #16 at [96, 20]: 18 cells, 1.840 cm³ deficit, accepted, 1 hulls.
- #17 at [98, 3]: 6 cells, 0.894 cm³ deficit, no 3x3, 0 hulls.
- #18 at [107, 10]: 108 cells, 17.467 cm³ deficit, no 3x3, 0 hulls.
back: 3/7 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 746, 'max_short_mm': 9.1845, 'phantom_cells': 653, 'max_phantom_mm': 12.3313}; after {'missing': 0, 'short_cells': 45, 'max_short_mm': 8.4586, 'phantom_cells': 653, 'max_phantom_mm': 12.3313}.

- #1 at [2, 192]: 33 cells, 4.869 cm³ deficit, no 3x3, 0 hulls.
- #2 at [4, 215]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #3 at [6, 214]: 39 cells, 4.755 cm³ deficit, accepted, 1 hulls.
- #4 at [8, 187]: 627 cells, 85.091 cm³ deficit, accepted, 1 hulls.
- #5 at [70, 211]: 10 cells, 1.049 cm³ deficit, no 3x3, 0 hulls.
- #6 at [87, 198]: 35 cells, 4.485 cm³ deficit, accepted, 1 hulls.
- #7 at [90, 172]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 61 convex pieces. No motion or articulation claimed.
