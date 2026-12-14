# ABO B07TLFBTNV: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 4.4512149 of 4.4512149 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/35 patches, 8 hulls; skipped 0 without a hit and 2 with d>80 mm. Before {'missing': 0, 'short_cells': 590, 'max_short_mm': 110.6499, 'phantom_cells': 632, 'max_phantom_mm': 11.3932}; after {'missing': 0, 'short_cells': 203, 'max_short_mm': 110.6499, 'phantom_cells': 632, 'max_phantom_mm': 11.3932}.

- #1 at [55, 102]: 23 cells, 5.308 cm³ deficit, no 3x3, 0 hulls.
- #2 at [56, 35]: 6 cells, 6.274 cm³ deficit, no 3x3, 0 hulls.
- #3 at [56, 98]: 6 cells, 5.396 cm³ deficit, no 3x3, 0 hulls.
- #4 at [57, 31]: 20 cells, 4.968 cm³ deficit, no 3x3, 0 hulls.
- #5 at [59, 38]: 3 cells, 0.342 cm³ deficit, no 3x3, 0 hulls.
- #6 at [59, 97]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #7 at [60, 74]: 30 cells, 3.152 cm³ deficit, no 3x3, 0 hulls.
- #8 at [64, 37]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #9 at [64, 98]: 1 cells, 0.146 cm³ deficit, no 3x3, 0 hulls.
- #10 at [70, 36]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #11 at [70, 99]: 21 cells, 2.853 cm³ deficit, no 3x3, 0 hulls.
- #12 at [76, 35]: 6 cells, 0.781 cm³ deficit, no 3x3, 0 hulls.
- #13 at [78, 31]: 3 cells, 0.537 cm³ deficit, no 3x3, 0 hulls.
- #14 at [78, 104]: 3 cells, 0.893 cm³ deficit, no 3x3, 0 hulls.
- #15 at [92, 105]: 38 cells, 15.396 cm³ deficit, no 3x3, 0 hulls.
- #16 at [103, 19]: 55 cells, 14.015 cm³ deficit, accepted, 1 hulls.
- #17 at [112, 103]: 2 cells, 0.347 cm³ deficit, no 3x3, 0 hulls.
- #18 at [113, 32]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #19 at [117, 104]: 3 cells, 0.350 cm³ deficit, no 3x3, 0 hulls.
- #20 at [118, 108]: 25 cells, 9.747 cm³ deficit, accepted, 1 hulls.
- #21 at [121, 30]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #22 at [121, 105]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #23 at [123, 2]: 10 cells, 1.761 cm³ deficit, no 3x3, 0 hulls.
- #24 at [124, 29]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #25 at [124, 106]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #26 at [124, 128]: 7 cells, 1.479 cm³ deficit, no 3x3, 0 hulls.
- #27 at [126, 13]: 1 cells, 0.287 cm³ deficit, no 3x3, 0 hulls.
- #28 at [126, 28]: 1 cells, 0.143 cm³ deficit, no 3x3, 0 hulls.
- #29 at [126, 107]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #30 at [126, 122]: 1 cells, 0.270 cm³ deficit, no 3x3, 0 hulls.
- #31 at [127, 26]: 2 cells, 0.285 cm³ deficit, no 3x3, 0 hulls.
- #32 at [127, 102]: 132 cells, 39.067 cm³ deficit, accepted, 3 hulls.
- #33 at [128, 3]: 133 cells, 29.761 cm³ deficit, accepted, 2 hulls.
- #34 at [131, 33]: 42 cells, 4.686 cm³ deficit, accepted, 1 hulls.
- #35 at [138, 89]: 5 cells, 0.533 cm³ deficit, no 3x3, 0 hulls.
back: 4/16 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 473, 'max_short_mm': 10.7217, 'phantom_cells': 0, 'max_phantom_mm': 3.2864}; after {'missing': 0, 'short_cells': 113, 'max_short_mm': 10.7217, 'phantom_cells': 0, 'max_phantom_mm': 3.2864}.

- #1 at [28, 100]: 10 cells, 1.148 cm³ deficit, no 3x3, 0 hulls.
- #2 at [29, 108]: 22 cells, 3.805 cm³ deficit, accepted, 1 hulls.
- #3 at [30, 125]: 3 cells, 0.348 cm³ deficit, no 3x3, 0 hulls.
- #4 at [30, 130]: 3 cells, 0.514 cm³ deficit, no 3x3, 0 hulls.
- #5 at [32, 133]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #6 at [33, 134]: 15 cells, 2.232 cm³ deficit, no 3x3, 0 hulls.
- #7 at [44, 119]: 44 cells, 5.548 cm³ deficit, accepted, 1 hulls.
- #8 at [46, 136]: 11 cells, 1.295 cm³ deficit, no 3x3, 0 hulls.
- #9 at [53, 100]: 14 cells, 1.585 cm³ deficit, no 3x3, 0 hulls.
- #10 at [61, 135]: 29 cells, 3.158 cm³ deficit, no 3x3, 0 hulls.
- #11 at [80, 109]: 210 cells, 27.615 cm³ deficit, accepted, 1 hulls.
- #12 at [81, 130]: 84 cells, 11.246 cm³ deficit, accepted, 1 hulls.
- #13 at [93, 100]: 14 cells, 1.853 cm³ deficit, no 3x3, 0 hulls.
- #14 at [96, 102]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #15 at [103, 125]: 5 cells, 0.600 cm³ deficit, no 3x3, 0 hulls.
- #16 at [105, 110]: 7 cells, 1.398 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 1 residual horizontal events. Final proxy: 60 convex pieces. No motion or articulation claimed.
