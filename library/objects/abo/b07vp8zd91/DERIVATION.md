# ABO B07VP8ZD91: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

7 bounded convex pieces. Connected components subdivided by 1 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 7 → 7 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 7.2388628 of 7.2395661 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 7 unchanged existing pieces + 30 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 15/20 patches, 18 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 14149, 'max_short_mm': 66.3214, 'phantom_cells': 3554, 'max_phantom_mm': 113.4356}; after {'missing': 0, 'short_cells': 1686, 'max_short_mm': 10.222, 'phantom_cells': 3554, 'max_phantom_mm': 113.4356}.

- #1 at [63, 3]: 1654 cells, 328.537 cm³ deficit, accepted, 2 hulls.
- #2 at [63, 40]: 19 cells, 2.444 cm³ deficit, no 3x3, 0 hulls.
- #3 at [63, 64]: 114 cells, 21.559 cm³ deficit, no 3x3, 0 hulls.
- #4 at [63, 183]: 1501 cells, 203.844 cm³ deficit, no feasible cut, 0 hulls.
- #5 at [64, 302]: 2944 cells, 504.324 cm³ deficit, accepted, 2 hulls.
- #6 at [65, 62]: 3611 cells, 638.072 cm³ deficit, accepted, 2 hulls.
- #7 at [67, 127]: 305 cells, 32.706 cm³ deficit, accepted, 1 hulls.
- #8 at [86, 135]: 265 cells, 32.948 cm³ deficit, accepted, 1 hulls.
- #9 at [101, 301]: 417 cells, 86.460 cm³ deficit, accepted, 1 hulls.
- #10 at [107, 27]: 1019 cells, 145.486 cm³ deficit, accepted, 1 hulls.
- #11 at [109, 122]: 866 cells, 116.123 cm³ deficit, accepted, 1 hulls.
- #12 at [111, 206]: 144 cells, 15.393 cm³ deficit, accepted, 1 hulls.
- #13 at [111, 244]: 532 cells, 62.080 cm³ deficit, accepted, 1 hulls.
- #14 at [146, 249]: 133 cells, 14.571 cm³ deficit, accepted, 1 hulls.
- #15 at [147, 305]: 34 cells, 3.617 cm³ deficit, accepted, 1 hulls.
- #16 at [150, 17]: 178 cells, 22.388 cm³ deficit, accepted, 1 hulls.
- #17 at [150, 64]: 230 cells, 28.956 cm³ deficit, accepted, 1 hulls.
- #18 at [152, 129]: 19 cells, 1.964 cm³ deficit, no 3x3, 0 hulls.
- #19 at [152, 244]: 137 cells, 16.998 cm³ deficit, accepted, 1 hulls.
- #20 at [154, 208]: 27 cells, 2.940 cm³ deficit, no 3x3, 0 hulls.
back: 10/11 patches, 12 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 5210, 'max_short_mm': 26.8792, 'phantom_cells': 2076, 'max_phantom_mm': 36.7805}; after {'missing': 1, 'short_cells': 12, 'max_short_mm': 12.3265, 'phantom_cells': 2076, 'max_phantom_mm': 36.7805}.

- #1 at [5, 134]: 927 cells, 330.121 cm³ deficit, accepted, 2 hulls.
- #2 at [21, 140]: 16 cells, 1.646 cm³ deficit, accepted, 1 hulls.
- #3 at [36, 134]: 169 cells, 20.781 cm³ deficit, accepted, 1 hulls.
- #4 at [84, 130]: 352 cells, 44.155 cm³ deficit, accepted, 1 hulls.
- #5 at [122, 151]: 209 cells, 46.275 cm³ deficit, accepted, 1 hulls.
- #6 at [132, 129]: 249 cells, 27.562 cm³ deficit, accepted, 1 hulls.
- #7 at [186, 154]: 100 cells, 19.796 cm³ deficit, accepted, 1 hulls.
- #8 at [192, 128]: 612 cells, 92.499 cm³ deficit, accepted, 1 hulls.
- #9 at [242, 126]: 2421 cells, 582.840 cm³ deficit, accepted, 2 hulls.
- #10 at [245, 153]: 144 cells, 35.508 cm³ deficit, accepted, 1 hulls.
- #11 at [352, 148]: 11 cells, 2.150 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 3 residual horizontal events. Final proxy: 37 convex pieces. No motion or articulation claimed.
