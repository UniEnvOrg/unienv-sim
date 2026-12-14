# ABO B075X4PT96: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 18.6341102 of 18.6730876 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 9/34 patches, 11 hulls; skipped 41 without a hit and 8 with d>80 mm. Before {'missing': 41, 'short_cells': 28147, 'max_short_mm': 327.2015, 'phantom_cells': 1108, 'max_phantom_mm': 30.8763}; after {'missing': 41, 'short_cells': 584, 'max_short_mm': 327.2015, 'phantom_cells': 1116, 'max_phantom_mm': 30.8763}.

- #1 at [66, 159]: 4 cells, 1.176 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 289]: 3 cells, 0.595 cm³ deficit, no 3x3, 0 hulls.
- #3 at [67, 423]: 1 cells, 0.576 cm³ deficit, no 3x3, 0 hulls.
- #4 at [69, 24]: 1 cells, 0.720 cm³ deficit, no 3x3, 0 hulls.
- #5 at [73, 156]: 924 cells, 164.777 cm³ deficit, accepted, 2 hulls.
- #6 at [73, 290]: 887 cells, 153.344 cm³ deficit, accepted, 2 hulls.
- #7 at [74, 161]: 2 cells, 0.314 cm³ deficit, no 3x3, 0 hulls.
- #8 at [75, 28]: 2 cells, 0.220 cm³ deficit, no 3x3, 0 hulls.
- #9 at [75, 164]: 5 cells, 0.656 cm³ deficit, no 3x3, 0 hulls.
- #10 at [75, 284]: 1 cells, 0.179 cm³ deficit, no 3x3, 0 hulls.
- #11 at [75, 296]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #12 at [76, 30]: 4 cells, 0.555 cm³ deficit, no 3x3, 0 hulls.
- #13 at [76, 280]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #14 at [76, 297]: 6 cells, 0.803 cm³ deficit, no 3x3, 0 hulls.
- #15 at [76, 412]: 3 cells, 0.416 cm³ deficit, no 3x3, 0 hulls.
- #16 at [77, 24]: 1007 cells, 175.644 cm³ deficit, accepted, 1 hulls.
- #17 at [77, 63]: 4693 cells, 749.647 cm³ deficit, accepted, 1 hulls.
- #18 at [77, 168]: 6 cells, 0.726 cm³ deficit, no 3x3, 0 hulls.
- #19 at [77, 274]: 6 cells, 0.737 cm³ deficit, no 3x3, 0 hulls.
- #20 at [77, 310]: 8484 cells, 1445.918 cm³ deficit, accepted, 1 hulls.
- #21 at [78, 190]: 2599 cells, 425.880 cm³ deficit, accepted, 1 hulls.
- #22 at [87, 233]: 2358 cells, 373.117 cm³ deficit, accepted, 1 hulls.
- #23 at [132, 36]: 4132 cells, 739.294 cm³ deficit, accepted, 1 hulls.
- #24 at [144, 177]: 2481 cells, 355.275 cm³ deficit, accepted, 1 hulls.
- #25 at [150, 22]: 407 cells, 57.056 cm³ deficit, remaining budget, 0 hulls.
- #26 at [185, 423]: 43 cells, 16.341 cm³ deficit, no 3x3, 0 hulls.
- #27 at [190, 153]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #28 at [193, 159]: 29 cells, 8.062 cm³ deficit, no 3x3, 0 hulls.
- #29 at [193, 293]: 27 cells, 7.345 cm³ deficit, no 3x3, 0 hulls.
- #30 at [200, 154]: 5 cells, 0.512 cm³ deficit, no 3x3, 0 hulls.
- #31 at [201, 20]: 6 cells, 3.741 cm³ deficit, no 3x3, 0 hulls.
- #32 at [202, 289]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #33 at [212, 149]: 3 cells, 0.321 cm³ deficit, no 3x3, 0 hulls.
- #34 at [213, 126]: 5 cells, 0.622 cm³ deficit, no 3x3, 0 hulls.
back: 4/15 patches, 5 hulls; skipped 41 without a hit and 14 with d>80 mm. Before {'missing': 41, 'short_cells': 10040, 'max_short_mm': 115.0007, 'phantom_cells': 359, 'max_phantom_mm': 157.3709}; after {'missing': 41, 'short_cells': 516, 'max_short_mm': 115.0007, 'phantom_cells': 371, 'max_phantom_mm': 157.3709}.

- #1 at [17, 156]: 44 cells, 6.981 cm³ deficit, remaining budget, 0 hulls.
- #2 at [25, 133]: 3427 cells, 952.861 cm³ deficit, accepted, 2 hulls.
- #3 at [107, 197]: 5 cells, 0.536 cm³ deficit, no 3x3, 0 hulls.
- #4 at [154, 137]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #5 at [160, 139]: 76 cells, 65.632 cm³ deficit, no 3x3, 0 hulls.
- #6 at [162, 193]: 1 cells, 1.245 cm³ deficit, no 3x3, 0 hulls.
- #7 at [163, 137]: 2720 cells, 880.754 cm³ deficit, accepted, 1 hulls.
- #8 at [268, 142]: 329 cells, 50.706 cm³ deficit, remaining budget, 0 hulls.
- #9 at [288, 168]: 21 cells, 21.718 cm³ deficit, no 3x3, 0 hulls.
- #10 at [289, 144]: 11 cells, 6.085 cm³ deficit, no 3x3, 0 hulls.
- #11 at [290, 185]: 10 cells, 13.932 cm³ deficit, no 3x3, 0 hulls.
- #12 at [291, 139]: 2955 cells, 960.557 cm³ deficit, accepted, 1 hulls.
- #13 at [292, 194]: 2 cells, 0.903 cm³ deficit, no 3x3, 0 hulls.
- #14 at [404, 140]: 422 cells, 77.070 cm³ deficit, accepted, 1 hulls.
- #15 at [426, 149]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 5 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
