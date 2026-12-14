# ABO B075X65R45: grey accent chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 4.0528438 of 4.0546384 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/9 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6965, 'max_short_mm': 48.4018, 'phantom_cells': 0, 'max_phantom_mm': 2.2189}; after {'missing': 0, 'short_cells': 6965, 'max_short_mm': 48.4018, 'phantom_cells': 0, 'max_phantom_mm': 2.2189}.

- #1 at [71, 33]: 6 cells, 3.420 cm³ deficit, no 3x3, 0 hulls.
- #2 at [71, 117]: 5 cells, 2.188 cm³ deficit, no 3x3, 0 hulls.
- #3 at [72, 122]: 1 cells, 0.359 cm³ deficit, no 3x3, 0 hulls.
- #4 at [73, 31]: 4 cells, 0.636 cm³ deficit, no 3x3, 0 hulls.
- #5 at [74, 121]: 4 cells, 1.127 cm³ deficit, no 3x3, 0 hulls.
- #6 at [76, 3]: 6932 cells, 1437.976 cm³ deficit, no feasible cut, 0 hulls.
- #7 at [79, 32]: 5 cells, 1.188 cm³ deficit, no 3x3, 0 hulls.
- #8 at [80, 120]: 6 cells, 1.328 cm³ deficit, no 3x3, 0 hulls.
- #9 at [94, 116]: 2 cells, 0.290 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 4 hulls; skipped 0 without a hit and 155 with d>80 mm. Before {'missing': 0, 'short_cells': 7601, 'max_short_mm': 105.5814, 'phantom_cells': 0, 'max_phantom_mm': 3.6009}; after {'missing': 0, 'short_cells': 122, 'max_short_mm': 104.0891, 'phantom_cells': 0, 'max_phantom_mm': 3.6009}.

- #1 at [6, 115]: 7428 cells, 3529.927 cm³ deficit, accepted, 4 hulls.
- #2 at [145, 126]: 18 cells, 34.296 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075x4vwkk`. Separate package, not an alias.
