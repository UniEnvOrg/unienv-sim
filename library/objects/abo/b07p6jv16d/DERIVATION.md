# ABO B07P6JV16D: grey upholstered sofa

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.0522329 of 14.0522329 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/15 patches, 0 hulls; skipped 0 without a hit and 21 with d>80 mm. Before {'missing': 0, 'short_cells': 30055, 'max_short_mm': 151.2331, 'phantom_cells': 22, 'max_phantom_mm': 27.6494}; after {'missing': 0, 'short_cells': 30055, 'max_short_mm': 151.2331, 'phantom_cells': 22, 'max_phantom_mm': 27.6494}.

- #1 at [51, 40]: 1 cells, 0.867 cm³ deficit, no 3x3, 0 hulls.
- #2 at [53, 404]: 1 cells, 0.339 cm³ deficit, no 3x3, 0 hulls.
- #3 at [55, 42]: 29963 cells, 6120.061 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [55, 403]: 1 cells, 0.374 cm³ deficit, no 3x3, 0 hulls.
- #5 at [58, 401]: 2 cells, 2.168 cm³ deficit, no 3x3, 0 hulls.
- #6 at [68, 140]: 28 cells, 2.911 cm³ deficit, no 3x3, 0 hulls.
- #7 at [152, 40]: 11 cells, 14.703 cm³ deficit, no 3x3, 0 hulls.
- #8 at [158, 43]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
- #9 at [163, 225]: 5 cells, 7.455 cm³ deficit, no 3x3, 0 hulls.
- #10 at [164, 215]: 10 cells, 1.189 cm³ deficit, no 3x3, 0 hulls.
- #11 at [168, 49]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #12 at [168, 227]: 1 cells, 0.273 cm³ deficit, no 3x3, 0 hulls.
- #13 at [168, 230]: 7 cells, 0.843 cm³ deficit, no 3x3, 0 hulls.
- #14 at [169, 51]: 1 cells, 0.163 cm³ deficit, no 3x3, 0 hulls.
- #15 at [170, 235]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
back: 0/0 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 0, 'max_short_mm': 0, 'phantom_cells': 131, 'max_phantom_mm': 127.7449}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 0, 'phantom_cells': 131, 'max_phantom_mm': 127.7449}.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b072c8q9n5`. Separate package, not an alias.
