# ABO B075X4F3Z2: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 18.5580098 of 18.5973715 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 11/39 patches, 12 hulls; skipped 39 without a hit and 24 with d>80 mm. Before {'missing': 39, 'short_cells': 27722, 'max_short_mm': 327.0688, 'phantom_cells': 1656, 'max_phantom_mm': 16.9818}; after {'missing': 39, 'short_cells': 203, 'max_short_mm': 327.0688, 'phantom_cells': 1662, 'max_phantom_mm': 16.9818}.

- #1 at [66, 161]: 1 cells, 0.344 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 291]: 1 cells, 0.180 cm³ deficit, no 3x3, 0 hulls.
- #3 at [68, 25]: 1 cells, 0.591 cm³ deficit, no 3x3, 0 hulls.
- #4 at [72, 290]: 4 cells, 0.700 cm³ deficit, no 3x3, 0 hulls.
- #5 at [73, 158]: 939 cells, 166.375 cm³ deficit, accepted, 2 hulls.
- #6 at [73, 162]: 1 cells, 0.179 cm³ deficit, no 3x3, 0 hulls.
- #7 at [74, 163]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #8 at [74, 293]: 883 cells, 151.782 cm³ deficit, accepted, 1 hulls.
- #9 at [75, 25]: 4 cells, 0.412 cm³ deficit, no 3x3, 0 hulls.
- #10 at [75, 31]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #11 at [75, 165]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #12 at [76, 32]: 4 cells, 0.551 cm³ deficit, no 3x3, 0 hulls.
- #13 at [76, 166]: 4 cells, 0.438 cm³ deficit, no 3x3, 0 hulls.
- #14 at [76, 281]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #15 at [76, 299]: 6 cells, 0.796 cm³ deficit, no 3x3, 0 hulls.
- #16 at [76, 412]: 3 cells, 0.412 cm³ deficit, no 3x3, 0 hulls.
- #17 at [77, 25]: 1014 cells, 175.558 cm³ deficit, accepted, 1 hulls.
- #18 at [77, 170]: 5 cells, 0.600 cm³ deficit, no 3x3, 0 hulls.
- #19 at [77, 275]: 5 cells, 0.681 cm³ deficit, no 3x3, 0 hulls.
- #20 at [77, 312]: 8300 cells, 1414.228 cm³ deficit, accepted, 1 hulls.
- #21 at [78, 65]: 2382 cells, 374.761 cm³ deficit, accepted, 1 hulls.
- #22 at [78, 192]: 2565 cells, 420.675 cm³ deficit, accepted, 1 hulls.
- #23 at [87, 114]: 2207 cells, 357.170 cm³ deficit, accepted, 1 hulls.
- #24 at [87, 234]: 2336 cells, 369.213 cm³ deficit, accepted, 1 hulls.
- #25 at [132, 38]: 4026 cells, 720.618 cm³ deficit, accepted, 1 hulls.
- #26 at [144, 179]: 2445 cells, 350.489 cm³ deficit, accepted, 1 hulls.
- #27 at [150, 25]: 417 cells, 57.824 cm³ deficit, accepted, 1 hulls.
- #28 at [177, 423]: 59 cells, 23.634 cm³ deficit, no 3x3, 0 hulls.
- #29 at [182, 161]: 33 cells, 28.667 cm³ deficit, no 3x3, 0 hulls.
- #30 at [195, 295]: 24 cells, 18.660 cm³ deficit, no 3x3, 0 hulls.
- #31 at [196, 427]: 1 cells, 0.223 cm³ deficit, no 3x3, 0 hulls.
- #32 at [198, 427]: 1 cells, 0.251 cm³ deficit, no 3x3, 0 hulls.
- #33 at [200, 154]: 3 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #34 at [200, 160]: 5 cells, 0.665 cm³ deficit, no 3x3, 0 hulls.
- #35 at [202, 23]: 2 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #36 at [202, 289]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #37 at [205, 23]: 4 cells, 2.638 cm³ deficit, no 3x3, 0 hulls.
- #38 at [212, 148]: 4 cells, 0.423 cm³ deficit, no 3x3, 0 hulls.
- #39 at [213, 127]: 4 cells, 0.515 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 3 hulls; skipped 29 without a hit and 0 with d>80 mm. Before {'missing': 29, 'short_cells': 3156, 'max_short_mm': 52.9129, 'phantom_cells': 114, 'max_phantom_mm': 155.0426}; after {'missing': 29, 'short_cells': 8, 'max_short_mm': 52.9129, 'phantom_cells': 140, 'max_phantom_mm': 155.0426}.

- #1 at [22, 171]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #2 at [26, 134]: 494 cells, 89.531 cm³ deficit, accepted, 2 hulls.
- #3 at [28, 141]: 2654 cells, 789.826 cm³ deficit, accepted, 1 hulls.
- #4 at [108, 197]: 5 cells, 0.536 cm³ deficit, no 3x3, 0 hulls.
- #5 at [160, 187]: 2 cells, 2.613 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 5 residual horizontal events. Final proxy: 63 convex pieces. No motion or articulation claimed.
