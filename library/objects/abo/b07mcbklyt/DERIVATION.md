# ABO B07MCBKLYT: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 64 → 64 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 1.4518117 of 1.5777309 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 209.44 cm² (7.569%), +y late 122.62 cm² (9.776%), -y early 79.10 cm² (6.306%), +y early 79.10 cm² (6.306%).


## seat-v1/A6 deficit fills; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/11 patches, 0 hulls; skipped 54 without a hit and 0 with d>80 mm. Before {'missing': 54, 'short_cells': 2485, 'max_short_mm': 58.8961, 'phantom_cells': 0, 'max_phantom_mm': 0.3697}; after {'missing': 54, 'short_cells': 2485, 'max_short_mm': 58.8961, 'phantom_cells': 0, 'max_phantom_mm': 0.3697}.

- #1 at [29, 4]: 169 cells, 87.588 cm³ deficit, remaining budget, 0 hulls.
- #2 at [29, 91]: 2 cells, 1.161 cm³ deficit, no 3x3, 0 hulls.
- #3 at [31, 25]: 1223 cells, 184.092 cm³ deficit, remaining budget, 0 hulls.
- #4 at [32, 92]: 4 cells, 0.757 cm³ deficit, no 3x3, 0 hulls.
- #5 at [36, 88]: 325 cells, 95.045 cm³ deficit, remaining budget, 0 hulls.
- #6 at [69, 23]: 68 cells, 7.011 cm³ deficit, remaining budget, 0 hulls.
- #7 at [86, 23]: 590 cells, 67.375 cm³ deficit, remaining budget, 0 hulls.
- #8 at [87, 3]: 4 cells, 1.060 cm³ deficit, no 3x3, 0 hulls.
- #9 at [95, 2]: 1 cells, 0.577 cm³ deficit, no 3x3, 0 hulls.
- #10 at [109, 30]: 12 cells, 1.228 cm³ deficit, no 3x3, 0 hulls.
- #11 at [115, 8]: 87 cells, 28.537 cm³ deficit, no 3x3, 0 hulls.
back: 0/7 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3276, 'max_short_mm': 21.4549, 'phantom_cells': 19, 'max_phantom_mm': 5.2561}; after {'missing': 0, 'short_cells': 3276, 'max_short_mm': 21.4549, 'phantom_cells': 19, 'max_phantom_mm': 5.2561}.

- #1 at [4, 102]: 633 cells, 170.112 cm³ deficit, remaining budget, 0 hulls.
- #2 at [15, 169]: 37 cells, 3.906 cm³ deficit, remaining budget, 0 hulls.
- #3 at [19, 114]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #4 at [29, 114]: 2242 cells, 383.883 cm³ deficit, remaining budget, 0 hulls.
- #5 at [34, 183]: 139 cells, 31.475 cm³ deficit, remaining budget, 0 hulls.
- #6 at [90, 112]: 223 cells, 40.578 cm³ deficit, remaining budget, 0 hulls.
- #7 at [90, 175]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: budget, 1 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.

Baseline retry: 10 µm collision coordinate quantization before hulling; up to 64 components. Original visual unchanged.
