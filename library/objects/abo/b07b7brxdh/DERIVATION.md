# ABO B07B7BRXDH: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 26 → 26 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 2.0101574 of 2.0101574 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 26 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/14 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 827, 'max_short_mm': 33.9864, 'phantom_cells': 1242, 'max_phantom_mm': 52.8564}; after {'missing': 0, 'short_cells': 81, 'max_short_mm': 17.2312, 'phantom_cells': 1242, 'max_phantom_mm': 52.8564}.

- #1 at [34, 5]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #2 at [35, 6]: 16 cells, 2.488 cm³ deficit, no 3x3, 0 hulls.
- #3 at [47, 94]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #4 at [53, 4]: 123 cells, 35.223 cm³ deficit, accepted, 1 hulls.
- #5 at [53, 75]: 384 cells, 48.423 cm³ deficit, accepted, 1 hulls.
- #6 at [61, 14]: 14 cells, 1.432 cm³ deficit, no 3x3, 0 hulls.
- #7 at [79, 22]: 84 cells, 8.592 cm³ deficit, accepted, 1 hulls.
- #8 at [87, 1]: 16 cells, 4.186 cm³ deficit, no 3x3, 0 hulls.
- #9 at [91, 96]: 6 cells, 1.447 cm³ deficit, no 3x3, 0 hulls.
- #10 at [94, 30]: 7 cells, 0.708 cm³ deficit, no 3x3, 0 hulls.
- #11 at [106, 4]: 13 cells, 1.800 cm³ deficit, no 3x3, 0 hulls.
- #12 at [106, 27]: 155 cells, 24.438 cm³ deficit, accepted, 1 hulls.
- #13 at [107, 40]: 6 cells, 0.607 cm³ deficit, no 3x3, 0 hulls.
- #14 at [112, 4]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
back: 1/4 patches, 1 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 153, 'max_short_mm': 27.8186, 'phantom_cells': 1147, 'max_phantom_mm': 9.4853}; after {'missing': 3, 'short_cells': 52, 'max_short_mm': 27.7584, 'phantom_cells': 1147, 'max_phantom_mm': 9.4853}.

- #1 at [7, 201]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #2 at [7, 208]: 101 cells, 21.813 cm³ deficit, accepted, 1 hulls.
- #3 at [64, 208]: 47 cells, 9.374 cm³ deficit, no 3x3, 0 hulls.
- #4 at [90, 199]: 4 cells, 0.413 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 3 residual horizontal events. Final proxy: 31 convex pieces. No motion or articulation claimed.
