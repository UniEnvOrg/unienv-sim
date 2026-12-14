# ABO B07P5LM42Y: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 15 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 14.9728010 of 14.9728010 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/2 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 205, 'max_short_mm': 10.4393, 'phantom_cells': 17703, 'max_phantom_mm': 12.8513}; after {'missing': 0, 'short_cells': 205, 'max_short_mm': 10.4393, 'phantom_cells': 17703, 'max_phantom_mm': 12.8513}.

- #1 at [178, 210]: 185 cells, 31.186 cm³ deficit, no 3x3, 0 hulls.
- #2 at [179, 181]: 20 cells, 2.370 cm³ deficit, no 3x3, 0 hulls.
back: 4/8 patches, 4 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 8625, 'max_short_mm': 53.7064, 'phantom_cells': 0, 'max_phantom_mm': 3.0984}; after {'missing': 1, 'short_cells': 59, 'max_short_mm': 53.7064, 'phantom_cells': 0, 'max_phantom_mm': 3.6011}.

- #1 at [60, 119]: 3040 cells, 527.791 cm³ deficit, accepted, 1 hulls.
- #2 at [151, 113]: 182 cells, 24.293 cm³ deficit, accepted, 1 hulls.
- #3 at [198, 94]: 703 cells, 184.081 cm³ deficit, accepted, 1 hulls.
- #4 at [220, 109]: 50 cells, 21.566 cm³ deficit, no 3x3, 0 hulls.
- #5 at [220, 145]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #6 at [221, 139]: 6 cells, 5.745 cm³ deficit, no 3x3, 0 hulls.
- #7 at [223, 94]: 4641 cells, 1041.695 cm³ deficit, accepted, 1 hulls.
- #8 at [229, 151]: 2 cells, 0.238 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 4 residual horizontal events. Final proxy: 52 convex pieces. No motion or articulation claimed.
