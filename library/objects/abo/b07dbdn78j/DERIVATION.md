# ABO B07DBDN78J: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

37 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 37 → 37 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 4.6080583 of 4.6080583 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 37 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/5 patches, 5 hulls; skipped 52 without a hit and 0 with d>80 mm. Before {'missing': 52, 'short_cells': 8063, 'max_short_mm': 11.5991, 'phantom_cells': 0, 'max_phantom_mm': 1.0733}; after {'missing': 52, 'short_cells': 2, 'max_short_mm': 4.0276, 'phantom_cells': 0, 'max_phantom_mm': 1.3408}.

- #1 at [41, 118]: 1581 cells, 287.462 cm³ deficit, accepted, 1 hulls.
- #2 at [42, 24]: 2537 cells, 355.018 cm³ deficit, accepted, 1 hulls.
- #3 at [43, 51]: 3048 cells, 521.677 cm³ deficit, accepted, 1 hulls.
- #4 at [136, 64]: 22 cells, 2.260 cm³ deficit, accepted, 1 hulls.
- #5 at [146, 32]: 875 cells, 138.812 cm³ deficit, accepted, 1 hulls.
back: 3/3 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5024, 'max_short_mm': 28.08, 'phantom_cells': 0, 'max_phantom_mm': 0.9196}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9908, 'phantom_cells': 0, 'max_phantom_mm': 2.5767}.

- #1 at [22, 115]: 4622 cells, 1101.050 cm³ deficit, accepted, 1 hulls.
- #2 at [119, 108]: 192 cells, 26.532 cm³ deficit, accepted, 1 hulls.
- #3 at [131, 126]: 210 cells, 26.111 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 45 convex pieces. No motion or articulation claimed.
