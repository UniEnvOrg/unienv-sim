# ABO B07B4MHCDR: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

35 bounded convex pieces. Connected components subdivided by 26 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 35 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 16.1832838 of 16.1832838 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 35 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 7 hulls; skipped 0 without a hit and 370 with d>80 mm. Before {'missing': 0, 'short_cells': 36868, 'max_short_mm': 214.1397, 'phantom_cells': 0, 'max_phantom_mm': 0.3603}; after {'missing': 0, 'short_cells': 123, 'max_short_mm': 214.1397, 'phantom_cells': 4, 'max_phantom_mm': 7.0224}.

- #1 at [72, 46]: 13065 cells, 3110.405 cm³ deficit, accepted, 3 hulls.
- #2 at [73, 23]: 1291 cells, 303.431 cm³ deficit, accepted, 1 hulls.
- #3 at [74, 266]: 11454 cells, 2529.181 cm³ deficit, accepted, 1 hulls.
- #4 at [78, 48]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [79, 49]: 4 cells, 0.437 cm³ deficit, no 3x3, 0 hulls.
- #6 at [138, 33]: 5288 cells, 1259.268 cm³ deficit, accepted, 1 hulls.
- #7 at [138, 253]: 5391 cells, 1239.402 cm³ deficit, accepted, 1 hulls.
- #8 at [182, 234]: 2 cells, 0.846 cm³ deficit, no 3x3, 0 hulls.
- #9 at [182, 458]: 2 cells, 0.720 cm³ deficit, no 3x3, 0 hulls.
back: 3/5 patches, 5 hulls; skipped 7 without a hit and 0 with d>80 mm. Before {'missing': 7, 'short_cells': 6562, 'max_short_mm': 31.0669, 'phantom_cells': 0, 'max_phantom_mm': 0.6477}; after {'missing': 7, 'short_cells': 2, 'max_short_mm': 4.2064, 'phantom_cells': 0, 'max_phantom_mm': 3.0777}.

- #1 at [23, 136]: 153 cells, 62.579 cm³ deficit, accepted, 1 hulls.
- #2 at [27, 118]: 6392 cells, 2170.434 cm³ deficit, accepted, 3 hulls.
- #3 at [29, 184]: 2 cells, 0.205 cm³ deficit, no 3x3, 0 hulls.
- #4 at [31, 178]: 13 cells, 1.404 cm³ deficit, accepted, 1 hulls.
- #5 at [200, 187]: 2 cells, 0.205 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 1 residual horizontal events. Final proxy: 47 convex pieces. No motion or articulation claimed.
