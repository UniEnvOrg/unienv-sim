# ABO B07P8SS172: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 18.2895049 of 18.2895049 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/27 patches, 16 hulls; skipped 0 without a hit and 123 with d>80 mm. Before {'missing': 0, 'short_cells': 29537, 'max_short_mm': 175.2185, 'phantom_cells': 692, 'max_phantom_mm': 41.6601}; after {'missing': 0, 'short_cells': 8903, 'max_short_mm': 174.5245, 'phantom_cells': 935, 'max_phantom_mm': 41.6601}.

- #1 at [84, 61]: 1 cells, 1.532 cm³ deficit, no 3x3, 0 hulls.
- #2 at [87, 389]: 1 cells, 1.537 cm³ deficit, no 3x3, 0 hulls.
- #3 at [88, 226]: 350 cells, 99.552 cm³ deficit, remaining budget, 0 hulls.
- #4 at [89, 63]: 611 cells, 167.087 cm³ deficit, remaining budget, 0 hulls.
- #5 at [90, 254]: 1932 cells, 496.575 cm³ deficit, remaining budget, 0 hulls.
- #6 at [91, 10]: 20302 cells, 5238.578 cm³ deficit, accepted, 16 hulls.
- #7 at [92, 85]: 789 cells, 164.669 cm³ deficit, remaining budget, 0 hulls.
- #8 at [110, 100]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #9 at [110, 269]: 2056 cells, 320.633 cm³ deficit, remaining budget, 0 hulls.
- #10 at [111, 103]: 1455 cells, 255.823 cm³ deficit, remaining budget, 0 hulls.
- #11 at [126, 372]: 222 cells, 27.740 cm³ deficit, remaining budget, 0 hulls.
- #12 at [127, 91]: 399 cells, 45.849 cm³ deficit, remaining budget, 0 hulls.
- #13 at [130, 210]: 94 cells, 9.926 cm³ deficit, remaining budget, 0 hulls.
- #14 at [138, 358]: 5 cells, 0.505 cm³ deficit, no 3x3, 0 hulls.
- #15 at [149, 161]: 143 cells, 17.740 cm³ deficit, remaining budget, 0 hulls.
- #16 at [151, 335]: 62 cells, 6.908 cm³ deficit, remaining budget, 0 hulls.
- #17 at [152, 108]: 36 cells, 3.771 cm³ deficit, remaining budget, 0 hulls.
- #18 at [155, 240]: 179 cells, 20.803 cm³ deficit, remaining budget, 0 hulls.
- #19 at [183, 14]: 13 cells, 2.539 cm³ deficit, no 3x3, 0 hulls.
- #20 at [184, 43]: 40 cells, 7.290 cm³ deficit, remaining budget, 0 hulls.
- #21 at [184, 424]: 33 cells, 4.075 cm³ deficit, remaining budget, 0 hulls.
- #22 at [193, 404]: 657 cells, 120.071 cm³ deficit, remaining budget, 0 hulls.
- #23 at [194, 420]: 9 cells, 0.927 cm³ deficit, no 3x3, 0 hulls.
- #24 at [218, 223]: 5 cells, 1.178 cm³ deficit, no 3x3, 0 hulls.
- #25 at [220, 45]: 13 cells, 1.357 cm³ deficit, remaining budget, 0 hulls.
- #26 at [223, 229]: 1 cells, 0.472 cm³ deficit, no 3x3, 0 hulls.
- #27 at [224, 243]: 5 cells, 0.529 cm³ deficit, no 3x3, 0 hulls.
back: 0/5 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6434, 'max_short_mm': 30.1954, 'phantom_cells': 256, 'max_phantom_mm': 26.9033}; after {'missing': 0, 'short_cells': 6434, 'max_short_mm': 30.1954, 'phantom_cells': 256, 'max_phantom_mm': 26.9033}.

- #1 at [21, 126]: 1 cells, 0.379 cm³ deficit, no 3x3, 0 hulls.
- #2 at [21, 128]: 6421 cells, 2812.027 cm³ deficit, remaining budget, 0 hulls.
- #3 at [22, 125]: 1 cells, 0.662 cm³ deficit, no 3x3, 0 hulls.
- #4 at [27, 184]: 1 cells, 0.145 cm³ deficit, no 3x3, 0 hulls.
- #5 at [32, 182]: 10 cells, 1.597 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 2 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
