# ABO B071FMSY5S: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 39 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.6725267 of 10.6725267 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/28 patches, 9 hulls; skipped 30 without a hit and 335 with d>80 mm. Before {'missing': 30, 'short_cells': 9168, 'max_short_mm': 178.2069, 'phantom_cells': 17, 'max_phantom_mm': 221.5003}; after {'missing': 30, 'short_cells': 381, 'max_short_mm': 178.2069, 'phantom_cells': 17, 'max_phantom_mm': 221.5003}.

- #1 at [78, 111]: 2267 cells, 444.369 cm³ deficit, accepted, 2 hulls.
- #2 at [79, 155]: 1 cells, 0.373 cm³ deficit, no 3x3, 0 hulls.
- #3 at [80, 28]: 2 cells, 0.611 cm³ deficit, no 3x3, 0 hulls.
- #4 at [80, 156]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #5 at [80, 238]: 2020 cells, 303.994 cm³ deficit, accepted, 1 hulls.
- #6 at [81, 30]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #7 at [81, 157]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #8 at [82, 31]: 3 cells, 0.336 cm³ deficit, no 3x3, 0 hulls.
- #9 at [82, 154]: 1 cells, 0.222 cm³ deficit, no 3x3, 0 hulls.
- #10 at [82, 158]: 3 cells, 0.337 cm³ deficit, no 3x3, 0 hulls.
- #11 at [83, 28]: 404 cells, 159.475 cm³ deficit, accepted, 1 hulls.
- #12 at [83, 153]: 452 cells, 227.212 cm³ deficit, accepted, 1 hulls.
- #13 at [123, 37]: 1327 cells, 156.674 cm³ deficit, accepted, 1 hulls.
- #14 at [123, 164]: 1336 cells, 157.566 cm³ deficit, accepted, 1 hulls.
- #15 at [183, 33]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #16 at [184, 34]: 3 cells, 0.312 cm³ deficit, no 3x3, 0 hulls.
- #17 at [184, 147]: 13 cells, 10.436 cm³ deficit, no 3x3, 0 hulls.
- #18 at [184, 160]: 4 cells, 0.415 cm³ deficit, no 3x3, 0 hulls.
- #19 at [190, 31]: 3 cells, 1.311 cm³ deficit, no 3x3, 0 hulls.
- #20 at [192, 46]: 489 cells, 183.380 cm³ deficit, accepted, 1 hulls.
- #21 at [192, 173]: 490 cells, 183.677 cm³ deficit, accepted, 1 hulls.
- #22 at [193, 34]: 4 cells, 0.419 cm³ deficit, no 3x3, 0 hulls.
- #23 at [193, 158]: 1 cells, 0.276 cm³ deficit, no 3x3, 0 hulls.
- #24 at [193, 160]: 2 cells, 0.221 cm³ deficit, no 3x3, 0 hulls.
- #25 at [193, 273]: 1 cells, 0.294 cm³ deficit, no 3x3, 0 hulls.
- #26 at [194, 162]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #27 at [195, 37]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #28 at [195, 163]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 6 hulls; skipped 0 without a hit and 40 with d>80 mm. Before {'missing': 0, 'short_cells': 7660, 'max_short_mm': 220.9407, 'phantom_cells': 0, 'max_phantom_mm': 3.2312}; after {'missing': 0, 'short_cells': 147, 'max_short_mm': 220.9407, 'phantom_cells': 0, 'max_phantom_mm': 3.2312}.

- #1 at [26, 127]: 73 cells, 23.807 cm³ deficit, no 3x3, 0 hulls.
- #2 at [29, 121]: 3679 cells, 1094.195 cm³ deficit, accepted, 2 hulls.
- #3 at [151, 109]: 34 cells, 12.761 cm³ deficit, no 3x3, 0 hulls.
- #4 at [154, 109]: 3834 cells, 1220.446 cm³ deficit, accepted, 4 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 63 convex pieces. No motion or articulation claimed.
