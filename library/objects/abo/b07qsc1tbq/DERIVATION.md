# ABO B07QSC1TBQ: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 16 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 15 → 15. Baseline covered scan area 1.3873059 of 1.3901297 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/13 patches, 2 hulls; skipped 5 without a hit and 1 with d>80 mm. Before {'missing': 5, 'short_cells': 254, 'max_short_mm': 390.4858, 'phantom_cells': 1001, 'max_phantom_mm': 103.824}; after {'missing': 5, 'short_cells': 39, 'max_short_mm': 390.4858, 'phantom_cells': 1001, 'max_phantom_mm': 103.824}.

- #1 at [29, 61]: 27 cells, 6.183 cm³ deficit, no 3x3, 0 hulls.
- #2 at [85, 4]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #3 at [86, 8]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #4 at [87, 5]: 1 cells, 0.142 cm³ deficit, no 3x3, 0 hulls.
- #5 at [87, 64]: 130 cells, 21.712 cm³ deficit, accepted, 1 hulls.
- #6 at [88, 6]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #7 at [89, 9]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #8 at [90, 7]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #9 at [92, 11]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
- #10 at [93, 12]: 1 cells, 0.176 cm³ deficit, no 3x3, 0 hulls.
- #11 at [94, 13]: 85 cells, 16.122 cm³ deficit, accepted, 1 hulls.
- #12 at [105, 61]: 2 cells, 0.302 cm³ deficit, no 3x3, 0 hulls.
- #13 at [106, 57]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 509, 'max_short_mm': 9.106, 'phantom_cells': 1420, 'max_phantom_mm': 46.8588}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9303, 'phantom_cells': 1420, 'max_phantom_mm': 46.8588}.

- #1 at [55, 138]: 509 cells, 81.778 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 15 residual horizontal events. Final proxy: 51 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
