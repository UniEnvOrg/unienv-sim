# ABO B07P8STJ2T: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 9 → 9. Baseline covered scan area 13.0382544 of 13.0382544 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/9 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 68, 'max_short_mm': 31.8494, 'phantom_cells': 10420, 'max_phantom_mm': 20.0942}; after {'missing': 0, 'short_cells': 68, 'max_short_mm': 31.8494, 'phantom_cells': 10420, 'max_phantom_mm': 20.0942}.

- #1 at [68, 187]: 2 cells, 1.590 cm³ deficit, no 3x3, 0 hulls.
- #2 at [70, 186]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [70, 189]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #4 at [179, 181]: 16 cells, 1.802 cm³ deficit, no 3x3, 0 hulls.
- #5 at [179, 213]: 7 cells, 0.748 cm³ deficit, no 3x3, 0 hulls.
- #6 at [179, 221]: 5 cells, 0.526 cm³ deficit, no 3x3, 0 hulls.
- #7 at [179, 243]: 19 cells, 2.179 cm³ deficit, no 3x3, 0 hulls.
- #8 at [179, 280]: 11 cells, 1.170 cm³ deficit, no 3x3, 0 hulls.
- #9 at [179, 308]: 6 cells, 0.664 cm³ deficit, no 3x3, 0 hulls.
back: 1/4 patches, 3 hulls; skipped 0 without a hit and 15 with d>80 mm. Before {'missing': 0, 'short_cells': 7813, 'max_short_mm': 205.9704, 'phantom_cells': 8, 'max_phantom_mm': 5.0322}; after {'missing': 0, 'short_cells': 3935, 'max_short_mm': 205.9704, 'phantom_cells': 9, 'max_phantom_mm': 5.0322}.

- #1 at [59, 93]: 3917 cells, 998.745 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [187, 129]: 2 cells, 0.395 cm³ deficit, no 3x3, 0 hulls.
- #3 at [188, 94]: 3878 cells, 1054.297 cm³ deficit, accepted, 3 hulls.
- #4 at [189, 144]: 1 cells, 0.838 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 9 residual horizontal events. Final proxy: 51 convex pieces. No motion or articulation claimed.
