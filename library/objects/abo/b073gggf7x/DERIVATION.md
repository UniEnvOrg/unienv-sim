# ABO B073GGGF7X: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

9 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 9 → 9 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 2.2494412 of 2.2494412 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 9 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/6 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5337, 'max_short_mm': 13.2709, 'phantom_cells': 0, 'max_phantom_mm': 1.3908}; after {'missing': 0, 'short_cells': 35, 'max_short_mm': 7.9181, 'phantom_cells': 0, 'max_phantom_mm': 1.3908}.

- #1 at [44, 3]: 693 cells, 151.170 cm³ deficit, accepted, 1 hulls.
- #2 at [44, 99]: 4081 cells, 533.678 cm³ deficit, accepted, 1 hulls.
- #3 at [44, 169]: 409 cells, 58.573 cm³ deficit, accepted, 1 hulls.
- #4 at [169, 55]: 119 cells, 13.176 cm³ deficit, accepted, 1 hulls.
- #5 at [172, 113]: 33 cells, 3.554 cm³ deficit, no 3x3, 0 hulls.
- #6 at [175, 176]: 2 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 13 convex pieces. No motion or articulation claimed.
