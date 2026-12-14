# ABO B07P5LM53Z: mustard accent chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

10 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 10 → 10 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 6.5561405 of 6.5597904 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 10 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/2 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 10402, 'max_short_mm': 42.2232, 'phantom_cells': 0, 'max_phantom_mm': 0.7796}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9964, 'phantom_cells': 0, 'max_phantom_mm': 3.7664}.

- #1 at [74, 27]: 9833 cells, 1819.832 cm³ deficit, accepted, 4 hulls.
- #2 at [178, 57]: 569 cells, 98.891 cm³ deficit, accepted, 1 hulls.
back: 4/4 patches, 6 hulls; skipped 44 without a hit and 4 with d>80 mm. Before {'missing': 44, 'short_cells': 3090, 'max_short_mm': 135.7565, 'phantom_cells': 3014, 'max_phantom_mm': 19.9898}; after {'missing': 44, 'short_cells': 4, 'max_short_mm': 135.7565, 'phantom_cells': 3014, 'max_phantom_mm': 19.9898}.

- #1 at [27, 105]: 455 cells, 67.060 cm³ deficit, accepted, 1 hulls.
- #2 at [27, 149]: 147 cells, 23.527 cm³ deficit, accepted, 1 hulls.
- #3 at [28, 148]: 1225 cells, 246.655 cm³ deficit, accepted, 3 hulls.
- #4 at [66, 105]: 1259 cells, 204.537 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07124wmzz`. Separate package, not an alias.
