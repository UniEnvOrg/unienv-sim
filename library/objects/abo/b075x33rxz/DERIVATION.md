# ABO B075X33RXZ: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 6 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 18 → 18. Baseline covered scan area 2.9309360 of 2.9309360 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 14 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/17 patches, 6 hulls; skipped 24 without a hit and 36 with d>80 mm. Before {'missing': 24, 'short_cells': 3916, 'max_short_mm': 283.0332, 'phantom_cells': 0, 'max_phantom_mm': 2.7672}; after {'missing': 24, 'short_cells': 134, 'max_short_mm': 283.0332, 'phantom_cells': 0, 'max_phantom_mm': 2.7672}.

- #1 at [43, 46]: 166 cells, 17.942 cm³ deficit, accepted, 1 hulls.
- #2 at [56, 111]: 24 cells, 2.498 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 25]: 166 cells, 16.869 cm³ deficit, accepted, 1 hulls.
- #4 at [77, 75]: 1440 cells, 174.742 cm³ deficit, accepted, 1 hulls.
- #5 at [111, 24]: 291 cells, 30.479 cm³ deficit, accepted, 1 hulls.
- #6 at [116, 114]: 18 cells, 26.861 cm³ deficit, no 3x3, 0 hulls.
- #7 at [139, 19]: 105 cells, 11.097 cm³ deficit, accepted, 1 hulls.
- #8 at [141, 112]: 29 cells, 6.246 cm³ deficit, no 3x3, 0 hulls.
- #9 at [143, 4]: 15 cells, 1.710 cm³ deficit, no 3x3, 0 hulls.
- #10 at [143, 14]: 1614 cells, 229.473 cm³ deficit, accepted, 1 hulls.
- #11 at [150, 110]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #12 at [164, 2]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #13 at [165, 6]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #14 at [168, 5]: 2 cells, 0.249 cm³ deficit, no 3x3, 0 hulls.
- #15 at [169, 109]: 1 cells, 0.328 cm³ deficit, no 3x3, 0 hulls.
- #16 at [171, 55]: 1 cells, 0.730 cm³ deficit, no 3x3, 0 hulls.
- #17 at [171, 79]: 4 cells, 2.616 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 18 residual horizontal events. Final proxy: 20 convex pieces. No motion or articulation claimed.
