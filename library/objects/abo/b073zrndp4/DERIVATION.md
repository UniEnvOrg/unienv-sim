# ABO B073ZRNDP4: navy upholstered sofa

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 13.8083335 of 13.8083335 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/17 patches, 12 hulls; skipped 0 without a hit and 216 with d>80 mm. Before {'missing': 0, 'short_cells': 29346, 'max_short_mm': 191.6386, 'phantom_cells': 10, 'max_phantom_mm': 24.6458}; after {'missing': 0, 'short_cells': 252, 'max_short_mm': 191.6386, 'phantom_cells': 10, 'max_phantom_mm': 24.6458}.

- #1 at [51, 40]: 1 cells, 0.997 cm³ deficit, no 3x3, 0 hulls.
- #2 at [54, 223]: 74 cells, 99.627 cm³ deficit, accepted, 2 hulls.
- #3 at [55, 43]: 14697 cells, 3008.234 cm³ deficit, accepted, 5 hulls.
- #4 at [56, 401]: 5 cells, 4.504 cm³ deficit, no 3x3, 0 hulls.
- #5 at [58, 226]: 14314 cells, 2940.089 cm³ deficit, accepted, 5 hulls.
- #6 at [137, 42]: 12 cells, 22.023 cm³ deficit, no 3x3, 0 hulls.
- #7 at [151, 41]: 7 cells, 9.668 cm³ deficit, no 3x3, 0 hulls.
- #8 at [157, 398]: 1 cells, 1.009 cm³ deficit, no 3x3, 0 hulls.
- #9 at [158, 227]: 1 cells, 1.448 cm³ deficit, no 3x3, 0 hulls.
- #10 at [159, 46]: 1 cells, 0.468 cm³ deficit, no 3x3, 0 hulls.
- #11 at [160, 228]: 1 cells, 0.373 cm³ deficit, no 3x3, 0 hulls.
- #12 at [161, 47]: 1 cells, 0.281 cm³ deficit, no 3x3, 0 hulls.
- #13 at [161, 50]: 7 cells, 0.833 cm³ deficit, no 3x3, 0 hulls.
- #14 at [161, 232]: 2 cells, 0.232 cm³ deficit, no 3x3, 0 hulls.
- #15 at [161, 234]: 4 cells, 0.500 cm³ deficit, no 3x3, 0 hulls.
- #16 at [162, 230]: 1 cells, 0.261 cm³ deficit, no 3x3, 0 hulls.
- #17 at [163, 232]: 1 cells, 1.649 cm³ deficit, no 3x3, 0 hulls.
back: 0/0 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 0, 'max_short_mm': 0, 'phantom_cells': 126, 'max_phantom_mm': 49.9083}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 0, 'phantom_cells': 126, 'max_phantom_mm': 49.9083}.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b072c8q9n5`. Separate package, not an alias.
