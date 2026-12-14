# ABO B07P5LN16X: tan upholstered sofa

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

33 bounded convex pieces. Connected components subdivided by 21 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 33 → 33 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.2737481 of 10.2785224 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 33 unchanged existing pieces + 24 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/13 patches, 11 hulls; skipped 7 without a hit and 104 with d>80 mm. Before {'missing': 7, 'short_cells': 18927, 'max_short_mm': 180.5669, 'phantom_cells': 37, 'max_phantom_mm': 5.9019}; after {'missing': 7, 'short_cells': 109, 'max_short_mm': 180.5669, 'phantom_cells': 40, 'max_phantom_mm': 5.9019}.

- #1 at [67, 26]: 1660 cells, 311.647 cm³ deficit, accepted, 1 hulls.
- #2 at [67, 274]: 2174 cells, 394.306 cm³ deficit, accepted, 1 hulls.
- #3 at [68, 113]: 3 cells, 0.362 cm³ deficit, no 3x3, 0 hulls.
- #4 at [69, 61]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #5 at [69, 103]: 10 cells, 1.037 cm³ deficit, no 3x3, 0 hulls.
- #6 at [69, 116]: 29 cells, 3.353 cm³ deficit, no 3x3, 0 hulls.
- #7 at [69, 134]: 4077 cells, 808.109 cm³ deficit, accepted, 4 hulls.
- #8 at [69, 180]: 2305 cells, 347.826 cm³ deficit, accepted, 1 hulls.
- #9 at [74, 52]: 1302 cells, 164.209 cm³ deficit, accepted, 1 hulls.
- #10 at [123, 40]: 3316 cells, 560.261 cm³ deficit, accepted, 1 hulls.
- #11 at [126, 173]: 3811 cells, 675.526 cm³ deficit, accepted, 1 hulls.
- #12 at [185, 85]: 134 cells, 78.282 cm³ deficit, accepted, 1 hulls.
- #13 at [189, 299]: 1 cells, 1.759 cm³ deficit, no 3x3, 0 hulls.
back: 10/11 patches, 13 hulls; skipped 8 without a hit and 82 with d>80 mm. Before {'missing': 8, 'short_cells': 7276, 'max_short_mm': 168.7308, 'phantom_cells': 4708, 'max_phantom_mm': 27.5962}; after {'missing': 8, 'short_cells': 101, 'max_short_mm': 168.7308, 'phantom_cells': 4708, 'max_phantom_mm': 27.5962}.

- #1 at [27, 114]: 2377 cells, 498.809 cm³ deficit, accepted, 3 hulls.
- #2 at [71, 116]: 181 cells, 20.349 cm³ deficit, accepted, 1 hulls.
- #3 at [115, 154]: 1065 cells, 175.549 cm³ deficit, accepted, 1 hulls.
- #4 at [118, 116]: 243 cells, 28.504 cm³ deficit, accepted, 1 hulls.
- #5 at [167, 156]: 889 cells, 132.649 cm³ deficit, accepted, 1 hulls.
- #6 at [168, 116]: 261 cells, 32.165 cm³ deficit, accepted, 1 hulls.
- #7 at [213, 116]: 297 cells, 38.300 cm³ deficit, accepted, 1 hulls.
- #8 at [216, 157]: 756 cells, 105.081 cm³ deficit, accepted, 1 hulls.
- #9 at [232, 183]: 18 cells, 2.440 cm³ deficit, no 3x3, 0 hulls.
- #10 at [260, 114]: 968 cells, 273.192 cm³ deficit, accepted, 2 hulls.
- #11 at [269, 157]: 139 cells, 15.411 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b072pzvy6c`. Separate package, not an alias.
