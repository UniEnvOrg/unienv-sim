# ABO B07HZ65Q43: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 16 → 16. Baseline covered scan area 16.1855551 of 16.1855551 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/8 patches, 6 hulls; skipped 0 without a hit and 49 with d>80 mm. Before {'missing': 0, 'short_cells': 29385, 'max_short_mm': 184.7536, 'phantom_cells': 0, 'max_phantom_mm': 0.0089}; after {'missing': 0, 'short_cells': 59, 'max_short_mm': 184.7536, 'phantom_cells': 0, 'max_phantom_mm': 3.0082}.

- #1 at [69, 309]: 2 cells, 1.508 cm³ deficit, no 3x3, 0 hulls.
- #2 at [70, 174]: 1 cells, 0.923 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 65]: 25530 cells, 5325.117 cm³ deficit, accepted, 5 hulls.
- #4 at [152, 55]: 3793 cells, 879.667 cm³ deficit, accepted, 1 hulls.
- #5 at [183, 416]: 2 cells, 0.218 cm³ deficit, no 3x3, 0 hulls.
- #6 at [185, 417]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #7 at [189, 45]: 4 cells, 0.659 cm³ deficit, no 3x3, 0 hulls.
- #8 at [190, 51]: 3 cells, 0.774 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 1 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 4007, 'max_short_mm': 24.7237, 'phantom_cells': 0, 'max_phantom_mm': 0.5105}; after {'missing': 1, 'short_cells': 3987, 'max_short_mm': 24.7237, 'phantom_cells': 0, 'max_phantom_mm': 0.5105}.

- #1 at [37, 160]: 20 cells, 4.587 cm³ deficit, accepted, 1 hulls.
- #2 at [38, 118]: 3987 cells, 1191.872 cm³ deficit, no feasible cut, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 16 residual horizontal events. Final proxy: 55 convex pieces. No motion or articulation claimed.
