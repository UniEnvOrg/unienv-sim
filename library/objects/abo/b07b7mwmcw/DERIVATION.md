# ABO B07B7MWMCW: blue office chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 40 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 1.5286938 of 1.5286938 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 14 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2610, 'max_short_mm': 34.092, 'phantom_cells': 10, 'max_phantom_mm': 5.8218}; after {'missing': 0, 'short_cells': 464, 'max_short_mm': 33.1215, 'phantom_cells': 20, 'max_phantom_mm': 6.0395}.

- #1 at [29, 2]: 1068 cells, 222.937 cm³ deficit, accepted, 10 hulls.
- #2 at [36, 81]: 435 cells, 94.233 cm³ deficit, remaining budget, 0 hulls.
- #3 at [39, 18]: 2 cells, 0.200 cm³ deficit, no 3x3, 0 hulls.
- #4 at [39, 75]: 37 cells, 3.973 cm³ deficit, accepted, 1 hulls.
- #5 at [59, 20]: 11 cells, 1.124 cm³ deficit, no 3x3, 0 hulls.
- #6 at [63, 27]: 473 cells, 52.205 cm³ deficit, accepted, 1 hulls.
- #7 at [67, 97]: 17 cells, 2.176 cm³ deficit, no 3x3, 0 hulls.
- #8 at [86, 3]: 462 cells, 90.359 cm³ deficit, accepted, 1 hulls.
- #9 at [98, 18]: 105 cells, 11.690 cm³ deficit, accepted, 1 hulls.
back: 1/20 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 231, 'max_short_mm': 9.8435, 'phantom_cells': 96, 'max_phantom_mm': 7.3623}; after {'missing': 0, 'short_cells': 152, 'max_short_mm': 9.8435, 'phantom_cells': 96, 'max_phantom_mm': 7.3623}.

- #1 at [9, 146]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #2 at [10, 149]: 27 cells, 4.071 cm³ deficit, no 3x3, 0 hulls.
- #3 at [14, 164]: 1 cells, 0.152 cm³ deficit, no 3x3, 0 hulls.
- #4 at [16, 141]: 7 cells, 0.762 cm³ deficit, no 3x3, 0 hulls.
- #5 at [19, 170]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.
- #6 at [20, 171]: 2 cells, 0.280 cm³ deficit, no 3x3, 0 hulls.
- #7 at [22, 172]: 2 cells, 0.258 cm³ deficit, no 3x3, 0 hulls.
- #8 at [46, 124]: 21 cells, 2.274 cm³ deficit, no 3x3, 0 hulls.
- #9 at [49, 121]: 79 cells, 9.334 cm³ deficit, accepted, 1 hulls.
- #10 at [60, 125]: 23 cells, 2.649 cm³ deficit, no 3x3, 0 hulls.
- #11 at [68, 126]: 15 cells, 1.752 cm³ deficit, no 3x3, 0 hulls.
- #12 at [71, 173]: 3 cells, 0.328 cm³ deficit, no 3x3, 0 hulls.
- #13 at [73, 124]: 20 cells, 2.406 cm³ deficit, no 3x3, 0 hulls.
- #14 at [76, 173]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #15 at [78, 172]: 2 cells, 0.282 cm³ deficit, no 3x3, 0 hulls.
- #16 at [80, 171]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #17 at [86, 158]: 11 cells, 1.433 cm³ deficit, no 3x3, 0 hulls.
- #18 at [88, 151]: 3 cells, 0.321 cm³ deficit, no 3x3, 0 hulls.
- #19 at [89, 157]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #20 at [90, 146]: 10 cells, 1.243 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b7gnfyw`. Separate package, not an alias.
