# ABO B075X3SHY9: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

25 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 25 → 25 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 6.2500890 of 6.2500890 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 25 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/6 patches, 4 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 7444, 'max_short_mm': 15.5941, 'phantom_cells': 0, 'max_phantom_mm': 2.7296}; after {'missing': 2, 'short_cells': 19, 'max_short_mm': 9.3436, 'phantom_cells': 0, 'max_phantom_mm': 3.085}.

- #1 at [54, 31]: 5205 cells, 865.172 cm³ deficit, accepted, 1 hulls.
- #2 at [54, 126]: 696 cells, 137.970 cm³ deficit, accepted, 2 hulls.
- #3 at [140, 40]: 1524 cells, 295.081 cm³ deficit, accepted, 1 hulls.
- #4 at [155, 30]: 3 cells, 0.410 cm³ deficit, no 3x3, 0 hulls.
- #5 at [160, 33]: 15 cells, 2.411 cm³ deficit, no 3x3, 0 hulls.
- #6 at [160, 138]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 7177, 'max_short_mm': 29.3939, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 5, 'max_short_mm': 5.9833, 'phantom_cells': 0, 'max_phantom_mm': 3.5135}.

- #1 at [29, 115]: 7172 cells, 2228.429 cm³ deficit, accepted, 1 hulls.
- #2 at [134, 184]: 3 cells, 0.362 cm³ deficit, no 3x3, 0 hulls.
- #3 at [141, 184]: 2 cells, 0.295 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 30 convex pieces. No motion or articulation claimed.
