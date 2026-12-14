# ABO B07P6JVMJL: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 2 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 19 → 19 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 9.8437673 of 9.8437673 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 19 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/3 patches, 4 hulls; skipped 5 without a hit and 5 with d>80 mm. Before {'missing': 5, 'short_cells': 2738, 'max_short_mm': 136.5785, 'phantom_cells': 8534, 'max_phantom_mm': 20.2133}; after {'missing': 5, 'short_cells': 5, 'max_short_mm': 136.5785, 'phantom_cells': 8821, 'max_phantom_mm': 20.2133}.

- #1 at [73, 26]: 2363 cells, 699.489 cm³ deficit, accepted, 2 hulls.
- #2 at [79, 242]: 321 cells, 44.043 cm³ deficit, accepted, 1 hulls.
- #3 at [137, 249]: 49 cells, 5.194 cm³ deficit, accepted, 1 hulls.
back: 2/3 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3620, 'max_short_mm': 30.2896, 'phantom_cells': 152, 'max_phantom_mm': 18.1161}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 7.1752, 'phantom_cells': 178, 'max_phantom_mm': 18.1161}.

- #1 at [26, 103]: 2382 cells, 704.161 cm³ deficit, accepted, 5 hulls.
- #2 at [104, 103]: 1237 cells, 316.753 cm³ deficit, accepted, 1 hulls.
- #3 at [135, 177]: 1 cells, 0.179 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 29 convex pieces. No motion or articulation claimed.
