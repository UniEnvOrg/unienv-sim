# ABO B07HYYBHW1: slate blue sleeper chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 14 → 14. Baseline covered scan area 10.2312777 of 10.2319545 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/12 patches, 6 hulls; skipped 0 without a hit and 18 with d>80 mm. Before {'missing': 0, 'short_cells': 12689, 'max_short_mm': 161.4076, 'phantom_cells': 199, 'max_phantom_mm': 251.3754}; after {'missing': 0, 'short_cells': 171, 'max_short_mm': 161.4076, 'phantom_cells': 199, 'max_phantom_mm': 251.3754}.

- #1 at [65, 52]: 12519 cells, 2242.010 cm³ deficit, accepted, 6 hulls.
- #2 at [115, 58]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #3 at [116, 43]: 13 cells, 1.517 cm³ deficit, no 3x3, 0 hulls.
- #4 at [137, 44]: 35 cells, 3.589 cm³ deficit, no 3x3, 0 hulls.
- #5 at [146, 38]: 34 cells, 12.692 cm³ deficit, no 3x3, 0 hulls.
- #6 at [165, 40]: 17 cells, 4.749 cm³ deficit, no 3x3, 0 hulls.
- #7 at [191, 214]: 6 cells, 0.670 cm³ deficit, no 3x3, 0 hulls.
- #8 at [192, 60]: 14 cells, 3.506 cm³ deficit, no 3x3, 0 hulls.
- #9 at [192, 196]: 4 cells, 0.444 cm³ deficit, no 3x3, 0 hulls.
- #10 at [193, 77]: 19 cells, 7.886 cm³ deficit, no 3x3, 0 hulls.
- #11 at [193, 174]: 8 cells, 4.531 cm³ deficit, no 3x3, 0 hulls.
- #12 at [194, 117]: 1 cells, 0.709 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1578, 'max_short_mm': 17.9176, 'phantom_cells': 11, 'max_phantom_mm': 85.597}; after {'missing': 0, 'short_cells': 18, 'max_short_mm': 6.909, 'phantom_cells': 11, 'max_phantom_mm': 85.597}.

- #1 at [104, 169]: 914 cells, 280.657 cm³ deficit, accepted, 1 hulls.
- #2 at [121, 127]: 646 cells, 81.519 cm³ deficit, accepted, 1 hulls.
- #3 at [169, 183]: 16 cells, 2.117 cm³ deficit, no 3x3, 0 hulls.
- #4 at [175, 185]: 2 cells, 0.221 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hz7k2tz`. Separate package, not an alias.
