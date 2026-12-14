# ABO B07HSF6Z8G: grey bar stool

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

29 bounded convex pieces. Connected components subdivided by 17 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 29 → 29 (budget 64). Lost through-rays and signed premature hits: 12 → 12. Baseline covered scan area 1.8435392 of 1.8795166 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 29 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/8 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1550, 'max_short_mm': 13.4387, 'phantom_cells': 775, 'max_phantom_mm': 87.1083}; after {'missing': 0, 'short_cells': 74, 'max_short_mm': 13.4387, 'phantom_cells': 775, 'max_phantom_mm': 87.1083}.

- #1 at [30, 11]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #2 at [39, 84]: 11 cells, 1.707 cm³ deficit, accepted, 1 hulls.
- #3 at [40, 40]: 47 cells, 10.325 cm³ deficit, no 3x3, 0 hulls.
- #4 at [51, 11]: 13 cells, 1.887 cm³ deficit, no 3x3, 0 hulls.
- #5 at [51, 77]: 334 cells, 57.097 cm³ deficit, accepted, 1 hulls.
- #6 at [61, 10]: 303 cells, 39.441 cm³ deficit, accepted, 1 hulls.
- #7 at [79, 40]: 13 cells, 1.319 cm³ deficit, no 3x3, 0 hulls.
- #8 at [97, 21]: 828 cells, 134.198 cm³ deficit, accepted, 1 hulls.
back: 2/8 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 85, 'max_short_mm': 22.4042, 'phantom_cells': 1824, 'max_phantom_mm': 38.5827}; after {'missing': 0, 'short_cells': 31, 'max_short_mm': 22.4042, 'phantom_cells': 1824, 'max_phantom_mm': 38.5827}.

- #1 at [9, 194]: 9 cells, 1.428 cm³ deficit, no 3x3, 0 hulls.
- #2 at [10, 191]: 4 cells, 0.404 cm³ deficit, no 3x3, 0 hulls.
- #3 at [14, 145]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #4 at [21, 168]: 31 cells, 3.656 cm³ deficit, accepted, 1 hulls.
- #5 at [23, 193]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #6 at [75, 169]: 15 cells, 1.647 cm³ deficit, no 3x3, 0 hulls.
- #7 at [82, 192]: 23 cells, 3.721 cm³ deficit, accepted, 1 hulls.
- #8 at [84, 145]: 1 cells, 0.560 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hsbn83z`. Separate package, not an alias.
