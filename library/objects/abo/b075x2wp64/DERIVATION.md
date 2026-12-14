# ABO B075X2WP64: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

39 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 39 → 39 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 7.5439518 of 7.5752843 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 39 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/12 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 13639, 'max_short_mm': 35.8419, 'phantom_cells': 1, 'max_phantom_mm': 9.6448}; after {'missing': 0, 'short_cells': 13639, 'max_short_mm': 35.8419, 'phantom_cells': 1, 'max_phantom_mm': 9.6448}.

- #1 at [59, 19]: 13627 cells, 3278.440 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [182, 2]: 1 cells, 0.176 cm³ deficit, no 3x3, 0 hulls.
- #3 at [182, 168]: 1 cells, 0.142 cm³ deficit, no 3x3, 0 hulls.
- #4 at [183, 17]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #5 at [183, 167]: 1 cells, 0.207 cm³ deficit, no 3x3, 0 hulls.
- #6 at [184, 5]: 1 cells, 0.178 cm³ deficit, no 3x3, 0 hulls.
- #7 at [184, 10]: 1 cells, 0.219 cm³ deficit, no 3x3, 0 hulls.
- #8 at [184, 14]: 1 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #9 at [184, 156]: 1 cells, 0.173 cm³ deficit, no 3x3, 0 hulls.
- #10 at [184, 160]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #11 at [184, 164]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #12 at [186, 151]: 2 cells, 0.884 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5307, 'max_short_mm': 17.1832, 'phantom_cells': 0, 'max_phantom_mm': 3.1077}; after {'missing': 0, 'short_cells': 8, 'max_short_mm': 4.9712, 'phantom_cells': 0, 'max_phantom_mm': 3.1077}.

- #1 at [20, 113]: 5299 cells, 1362.829 cm³ deficit, accepted, 1 hulls.
- #2 at [153, 151]: 8 cells, 0.903 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 40 convex pieces. No motion or articulation claimed.
