# ABO B07DBF3L36: amazon brand – ravenna home kristopher modern flared arm sofa, cream

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 37 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 9 → 9. Baseline covered scan area 15.8338446 of 15.8339413 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07dbdx1h5`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/11 patches, 9 hulls; skipped 0 without a hit and 202 with d>80 mm. Before {'missing': 0, 'short_cells': 11651, 'max_short_mm': 143.0274, 'phantom_cells': 1163, 'max_phantom_mm': 14.7751}; after {'missing': 0, 'short_cells': 166, 'max_short_mm': 143.0274, 'phantom_cells': 1163, 'max_phantom_mm': 14.7751}.

- #1 at [76, 53]: 164 cells, 114.243 cm³ deficit, accepted, 2 hulls.
- #2 at [76, 226]: 3 cells, 0.349 cm³ deficit, no 3x3, 0 hulls.
- #3 at [76, 397]: 215 cells, 103.292 cm³ deficit, accepted, 1 hulls.
- #4 at [91, 226]: 196 cells, 116.349 cm³ deficit, accepted, 1 hulls.
- #5 at [97, 233]: 6754 cells, 1201.681 cm³ deficit, accepted, 1 hulls.
- #6 at [104, 183]: 1366 cells, 192.152 cm³ deficit, accepted, 1 hulls.
- #7 at [107, 368]: 1238 cells, 171.919 cm³ deficit, accepted, 1 hulls.
- #8 at [114, 66]: 203 cells, 22.924 cm³ deficit, accepted, 1 hulls.
- #9 at [136, 81]: 1308 cells, 162.818 cm³ deficit, accepted, 1 hulls.
- #10 at [184, 52]: 1 cells, 1.011 cm³ deficit, no 3x3, 0 hulls.
- #11 at [184, 401]: 1 cells, 0.590 cm³ deficit, no 3x3, 0 hulls.
back: 2/18 patches, 7 hulls; skipped 3 without a hit and 4 with d>80 mm. Before {'missing': 3, 'short_cells': 4491, 'max_short_mm': 107.8861, 'phantom_cells': 401, 'max_phantom_mm': 20.8384}; after {'missing': 3, 'short_cells': 166, 'max_short_mm': 107.8861, 'phantom_cells': 406, 'max_phantom_mm': 20.8384}.

- #1 at [226, 110]: 62 cells, 42.908 cm³ deficit, no 3x3, 0 hulls.
- #2 at [226, 154]: 6 cells, 5.881 cm³ deficit, no 3x3, 0 hulls.
- #3 at [226, 162]: 3 cells, 2.943 cm³ deficit, no 3x3, 0 hulls.
- #4 at [227, 168]: 3 cells, 2.020 cm³ deficit, no 3x3, 0 hulls.
- #5 at [228, 174]: 8 cells, 2.231 cm³ deficit, no 3x3, 0 hulls.
- #6 at [229, 125]: 3961 cells, 1661.189 cm³ deficit, accepted, 4 hulls.
- #7 at [236, 185]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #8 at [238, 182]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.
- #9 at [238, 184]: 1 cells, 0.135 cm³ deficit, no 3x3, 0 hulls.
- #10 at [365, 187]: 3 cells, 0.339 cm³ deficit, no 3x3, 0 hulls.
- #11 at [389, 120]: 364 cells, 122.334 cm³ deficit, accepted, 3 hulls.
- #12 at [402, 112]: 2 cells, 0.328 cm³ deficit, no 3x3, 0 hulls.
- #13 at [406, 129]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #14 at [407, 132]: 1 cells, 0.191 cm³ deficit, no 3x3, 0 hulls.
- #15 at [408, 137]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.
- #16 at [409, 140]: 2 cells, 0.340 cm³ deficit, no 3x3, 0 hulls.
- #17 at [411, 160]: 63 cells, 12.998 cm³ deficit, remaining budget, 0 hulls.
- #18 at [414, 156]: 4 cells, 0.729 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
