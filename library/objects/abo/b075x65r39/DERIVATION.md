# ABO B075X65R39: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 18.9734804 of 18.9734804 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/28 patches, 3 hulls; skipped 0 without a hit and 106 with d>80 mm. Before {'missing': 0, 'short_cells': 38316, 'max_short_mm': 179.4459, 'phantom_cells': 0, 'max_phantom_mm': 2.6656}; after {'missing': 0, 'short_cells': 38108, 'max_short_mm': 179.4459, 'phantom_cells': 0, 'max_phantom_mm': 2.6656}.

- #1 at [51, 466]: 2 cells, 0.426 cm³ deficit, no 3x3, 0 hulls.
- #2 at [63, 467]: 3 cells, 0.731 cm³ deficit, no 3x3, 0 hulls.
- #3 at [66, 30]: 64 cells, 8.715 cm³ deficit, accepted, 1 hulls.
- #4 at [67, 33]: 7 cells, 4.439 cm³ deficit, no 3x3, 0 hulls.
- #5 at [68, 435]: 4 cells, 1.507 cm³ deficit, no 3x3, 0 hulls.
- #6 at [69, 467]: 8 cells, 1.764 cm³ deficit, no 3x3, 0 hulls.
- #7 at [72, 37]: 37894 cells, 11076.384 cm³ deficit, no feasible cut, 0 hulls.
- #8 at [76, 440]: 10 cells, 1.080 cm³ deficit, no 3x3, 0 hulls.
- #9 at [78, 466]: 2 cells, 0.216 cm³ deficit, no 3x3, 0 hulls.
- #10 at [80, 438]: 2 cells, 0.227 cm³ deficit, no 3x3, 0 hulls.
- #11 at [98, 466]: 20 cells, 2.075 cm³ deficit, no 3x3, 0 hulls.
- #12 at [112, 30]: 114 cells, 15.733 cm³ deficit, accepted, 1 hulls.
- #13 at [119, 438]: 30 cells, 3.339 cm³ deficit, accepted, 1 hulls.
- #14 at [121, 466]: 4 cells, 0.666 cm³ deficit, no 3x3, 0 hulls.
- #15 at [144, 465]: 13 cells, 1.766 cm³ deficit, no 3x3, 0 hulls.
- #16 at [162, 439]: 3 cells, 0.336 cm³ deficit, no 3x3, 0 hulls.
- #17 at [163, 465]: 1 cells, 0.167 cm³ deficit, no 3x3, 0 hulls.
- #18 at [164, 464]: 1 cells, 0.465 cm³ deficit, no 3x3, 0 hulls.
- #19 at [175, 165]: 2 cells, 2.761 cm³ deficit, no 3x3, 0 hulls.
- #20 at [180, 164]: 2 cells, 2.124 cm³ deficit, no 3x3, 0 hulls.
- #21 at [180, 430]: 1 cells, 0.255 cm³ deficit, no 3x3, 0 hulls.
- #22 at [182, 296]: 1 cells, 0.528 cm³ deficit, no 3x3, 0 hulls.
- #23 at [182, 427]: 6 cells, 0.900 cm³ deficit, no 3x3, 0 hulls.
- #24 at [183, 293]: 6 cells, 0.812 cm³ deficit, no 3x3, 0 hulls.
- #25 at [184, 163]: 1 cells, 0.274 cm³ deficit, no 3x3, 0 hulls.
- #26 at [186, 426]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #27 at [188, 174]: 4 cells, 0.766 cm³ deficit, no 3x3, 0 hulls.
- #28 at [188, 307]: 4 cells, 1.059 cm³ deficit, no 3x3, 0 hulls.
back: 3/7 patches, 3 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 392, 'max_short_mm': 45.0484, 'phantom_cells': 0, 'max_phantom_mm': 2.8639}; after {'missing': 1, 'short_cells': 44, 'max_short_mm': 45.0484, 'phantom_cells': 0, 'max_phantom_mm': 2.8639}.

- #1 at [164, 170]: 33 cells, 9.109 cm³ deficit, no 3x3, 0 hulls.
- #2 at [168, 176]: 6 cells, 0.608 cm³ deficit, no 3x3, 0 hulls.
- #3 at [171, 186]: 111 cells, 26.200 cm³ deficit, accepted, 1 hulls.
- #4 at [211, 193]: 4 cells, 0.442 cm³ deficit, no 3x3, 0 hulls.
- #5 at [242, 185]: 138 cells, 25.039 cm³ deficit, accepted, 1 hulls.
- #6 at [285, 175]: 99 cells, 37.117 cm³ deficit, accepted, 1 hulls.
- #7 at [296, 187]: 1 cells, 1.126 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 54 convex pieces. No motion or articulation claimed.
