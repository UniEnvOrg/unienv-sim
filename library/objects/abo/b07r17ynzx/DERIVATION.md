# ABO B07R17YNZX: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

45 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 45 → 45 (budget 64). Lost through-rays and signed premature hits: 11 → 11. Baseline covered scan area 1.3153720 of 1.3153720 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 45 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/5 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 178, 'max_short_mm': 31.1627, 'phantom_cells': 1365, 'max_phantom_mm': 21.1787}; after {'missing': 0, 'short_cells': 56, 'max_short_mm': 31.1627, 'phantom_cells': 1365, 'max_phantom_mm': 21.1787}.

- #1 at [25, 83]: 10 cells, 1.507 cm³ deficit, no 3x3, 0 hulls.
- #2 at [77, 83]: 7 cells, 1.097 cm³ deficit, no 3x3, 0 hulls.
- #3 at [86, 82]: 22 cells, 5.897 cm³ deficit, no 3x3, 0 hulls.
- #4 at [88, 2]: 17 cells, 4.478 cm³ deficit, no 3x3, 0 hulls.
- #5 at [91, 5]: 122 cells, 17.708 cm³ deficit, accepted, 1 hulls.
back: 4/6 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 264, 'max_short_mm': 22.1287, 'phantom_cells': 481, 'max_phantom_mm': 14.1628}; after {'missing': 0, 'short_cells': 12, 'max_short_mm': 5.6064, 'phantom_cells': 481, 'max_phantom_mm': 14.1628}.

- #1 at [2, 172]: 34 cells, 3.931 cm³ deficit, accepted, 1 hulls.
- #2 at [2, 195]: 75 cells, 15.927 cm³ deficit, accepted, 1 hulls.
- #3 at [9, 220]: 6 cells, 0.698 cm³ deficit, no 3x3, 0 hulls.
- #4 at [17, 221]: 6 cells, 0.739 cm³ deficit, no 3x3, 0 hulls.
- #5 at [77, 172]: 57 cells, 6.852 cm³ deficit, accepted, 1 hulls.
- #6 at [79, 192]: 86 cells, 13.507 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 11 residual horizontal events. Final proxy: 50 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
