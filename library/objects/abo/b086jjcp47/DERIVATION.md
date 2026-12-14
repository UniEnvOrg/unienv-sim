# ABO B086JJCP47: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

36 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 36 → 36 (budget 64). Lost through-rays and signed premature hits: 15 → 15. Baseline covered scan area 1.4646439 of 1.4646439 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 36 unchanged existing pieces + 24 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/6 patches, 19 hulls; skipped 10 without a hit and 0 with d>80 mm. Before {'missing': 10, 'short_cells': 4088, 'max_short_mm': 51.3975, 'phantom_cells': 25, 'max_phantom_mm': 12.9025}; after {'missing': 10, 'short_cells': 64, 'max_short_mm': 9.7068, 'phantom_cells': 25, 'max_phantom_mm': 12.9025}.

- #1 at [38, 2]: 3782 cells, 665.134 cm³ deficit, accepted, 18 hulls.
- #2 at [47, 40]: 235 cells, 25.859 cm³ deficit, accepted, 1 hulls.
- #3 at [50, 4]: 3 cells, 0.376 cm³ deficit, no 3x3, 0 hulls.
- #4 at [108, 77]: 8 cells, 0.843 cm³ deficit, no 3x3, 0 hulls.
- #5 at [118, 41]: 58 cells, 10.206 cm³ deficit, no 3x3, 0 hulls.
- #6 at [119, 4]: 2 cells, 0.299 cm³ deficit, no 3x3, 0 hulls.
back: 3/3 patches, 5 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 1477, 'max_short_mm': 18.2851, 'phantom_cells': 205, 'max_phantom_mm': 9.6349}; after {'missing': 5, 'short_cells': 0, 'max_short_mm': 3.9249, 'phantom_cells': 205, 'max_phantom_mm': 9.6349}.

- #1 at [3, 172]: 158 cells, 32.706 cm³ deficit, accepted, 2 hulls.
- #2 at [10, 124]: 94 cells, 12.499 cm³ deficit, accepted, 1 hulls.
- #3 at [55, 122]: 1225 cells, 252.830 cm³ deficit, accepted, 2 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 15 residual horizontal events. Final proxy: 60 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
