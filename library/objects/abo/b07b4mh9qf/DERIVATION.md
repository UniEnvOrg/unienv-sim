# ABO B07B4MH9QF: brown accent chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

22 bounded convex pieces. Connected components subdivided by 14 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 22 → 22 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 6.5624078 of 6.5624078 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 22 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/8 patches, 2 hulls; skipped 0 without a hit and 2 with d>80 mm. Before {'missing': 0, 'short_cells': 7077, 'max_short_mm': 175.7125, 'phantom_cells': 426, 'max_phantom_mm': 9.472}; after {'missing': 0, 'short_cells': 218, 'max_short_mm': 175.7125, 'phantom_cells': 426, 'max_phantom_mm': 9.472}.

- #1 at [51, 163]: 53 cells, 6.586 cm³ deficit, no 3x3, 0 hulls.
- #2 at [53, 23]: 1 cells, 1.028 cm³ deficit, no 3x3, 0 hulls.
- #3 at [55, 22]: 136 cells, 38.104 cm³ deficit, no 3x3, 0 hulls.
- #4 at [60, 28]: 5539 cells, 1012.994 cm³ deficit, accepted, 1 hulls.
- #5 at [62, 99]: 1320 cells, 166.918 cm³ deficit, accepted, 1 hulls.
- #6 at [122, 164]: 20 cells, 4.418 cm³ deficit, no 3x3, 0 hulls.
- #7 at [154, 164]: 5 cells, 0.829 cm³ deficit, no 3x3, 0 hulls.
- #8 at [161, 165]: 1 cells, 0.139 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1418, 'max_short_mm': 32.6996, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.8776, 'phantom_cells': 0, 'max_phantom_mm': 2.444}.

- #1 at [21, 116]: 1418 cells, 464.682 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4fzkfk`. Separate package, not an alias.
