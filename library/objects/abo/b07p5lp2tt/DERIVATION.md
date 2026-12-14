# ABO B07P5LP2TT: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 13.2907933 of 13.2907951 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/21 patches, 6 hulls; skipped 53 without a hit and 13 with d>80 mm. Before {'missing': 53, 'short_cells': 18993, 'max_short_mm': 275.5494, 'phantom_cells': 50, 'max_phantom_mm': 5.5998}; after {'missing': 53, 'short_cells': 293, 'max_short_mm': 275.5494, 'phantom_cells': 50, 'max_phantom_mm': 5.5998}.

- #1 at [74, 35]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 176]: 345 cells, 48.829 cm³ deficit, accepted, 1 hulls.
- #3 at [75, 45]: 8727 cells, 1756.133 cm³ deficit, accepted, 1 hulls.
- #4 at [76, 35]: 658 cells, 130.083 cm³ deficit, accepted, 1 hulls.
- #5 at [76, 187]: 7232 cells, 1512.753 cm³ deficit, accepted, 1 hulls.
- #6 at [86, 220]: 4 cells, 0.404 cm³ deficit, no 3x3, 0 hulls.
- #7 at [86, 219]: 500 cells, 69.068 cm³ deficit, accepted, 1 hulls.
- #8 at [106, 171]: 23 cells, 7.202 cm³ deficit, no 3x3, 0 hulls.
- #9 at [124, 176]: 63 cells, 7.999 cm³ deficit, remaining budget, 0 hulls.
- #10 at [141, 34]: 71 cells, 17.525 cm³ deficit, remaining budget, 0 hulls.
- #11 at [147, 166]: 80 cells, 15.287 cm³ deficit, remaining budget, 0 hulls.
- #12 at [164, 183]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #13 at [168, 192]: 1238 cells, 205.991 cm³ deficit, accepted, 1 hulls.
- #14 at [169, 178]: 3 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.
- #15 at [182, 37]: 5 cells, 0.633 cm³ deficit, no 3x3, 0 hulls.
- #16 at [184, 174]: 1 cells, 0.160 cm³ deficit, no 3x3, 0 hulls.
- #17 at [185, 176]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #18 at [186, 178]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #19 at [186, 297]: 2 cells, 1.631 cm³ deficit, no 3x3, 0 hulls.
- #20 at [188, 53]: 21 cells, 23.342 cm³ deficit, no 3x3, 0 hulls.
- #21 at [188, 187]: 3 cells, 0.910 cm³ deficit, no 3x3, 0 hulls.
back: 1/14 patches, 10 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 6595, 'max_short_mm': 55.8295, 'phantom_cells': 0, 'max_phantom_mm': 3.5483}; after {'missing': 3, 'short_cells': 69, 'max_short_mm': 47.604, 'phantom_cells': 13, 'max_phantom_mm': 7.9766}.

- #1 at [35, 114]: 6523 cells, 1916.962 cm³ deficit, accepted, 10 hulls.
- #2 at [62, 178]: 1 cells, 0.779 cm³ deficit, no 3x3, 0 hulls.
- #3 at [137, 177]: 4 cells, 0.730 cm³ deficit, no 3x3, 0 hulls.
- #4 at [146, 152]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #5 at [170, 151]: 4 cells, 0.586 cm³ deficit, no 3x3, 0 hulls.
- #6 at [170, 164]: 2 cells, 0.207 cm³ deficit, no 3x3, 0 hulls.
- #7 at [170, 168]: 3 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.
- #8 at [172, 160]: 26 cells, 10.572 cm³ deficit, no 3x3, 0 hulls.
- #9 at [173, 147]: 3 cells, 0.370 cm³ deficit, no 3x3, 0 hulls.
- #10 at [179, 174]: 6 cells, 1.227 cm³ deficit, no 3x3, 0 hulls.
- #11 at [180, 179]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #12 at [267, 177]: 2 cells, 0.221 cm³ deficit, no 3x3, 0 hulls.
- #13 at [298, 172]: 18 cells, 2.964 cm³ deficit, remaining budget, 0 hulls.
- #14 at [305, 173]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
