# ABO B07QCMBKN8: wide grey armchair with rounded arms and short feet

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 6 → 6. Baseline covered scan area 10.5343369 of 10.5343369 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qcmbmw7`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/32 patches, 7 hulls; skipped 4 without a hit and 2 with d>80 mm. Before {'missing': 4, 'short_cells': 1779, 'max_short_mm': 240.3153, 'phantom_cells': 509, 'max_phantom_mm': 15.6178}; after {'missing': 4, 'short_cells': 205, 'max_short_mm': 240.3153, 'phantom_cells': 512, 'max_phantom_mm': 15.6178}.

- #1 at [91, 45]: 106 cells, 12.600 cm³ deficit, accepted, 1 hulls.
- #2 at [91, 192]: 144 cells, 16.666 cm³ deficit, accepted, 1 hulls.
- #3 at [120, 198]: 11 cells, 2.699 cm³ deficit, no 3x3, 0 hulls.
- #4 at [126, 43]: 26 cells, 6.336 cm³ deficit, accepted, 1 hulls.
- #5 at [127, 198]: 12 cells, 2.303 cm³ deficit, no 3x3, 0 hulls.
- #6 at [138, 45]: 1 cells, 0.176 cm³ deficit, no 3x3, 0 hulls.
- #7 at [162, 202]: 12 cells, 1.646 cm³ deficit, accepted, 1 hulls.
- #8 at [164, 37]: 23 cells, 4.253 cm³ deficit, no 3x3, 0 hulls.
- #9 at [167, 34]: 1 cells, 0.607 cm³ deficit, no 3x3, 0 hulls.
- #10 at [167, 210]: 2 cells, 1.050 cm³ deficit, no 3x3, 0 hulls.
- #11 at [168, 5]: 1 cells, 0.375 cm³ deficit, no 3x3, 0 hulls.
- #12 at [168, 33]: 1 cells, 0.201 cm³ deficit, no 3x3, 0 hulls.
- #13 at [168, 238]: 1 cells, 0.742 cm³ deficit, no 3x3, 0 hulls.
- #14 at [169, 23]: 3 cells, 4.977 cm³ deficit, no 3x3, 0 hulls.
- #15 at [169, 218]: 2 cells, 0.661 cm³ deficit, no 3x3, 0 hulls.
- #16 at [170, 14]: 6 cells, 5.334 cm³ deficit, no 3x3, 0 hulls.
- #17 at [170, 224]: 6 cells, 3.621 cm³ deficit, no 3x3, 0 hulls.
- #18 at [174, 237]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.
- #19 at [175, 5]: 904 cells, 134.541 cm³ deficit, accepted, 1 hulls.
- #20 at [175, 9]: 2 cells, 0.317 cm³ deficit, no 3x3, 0 hulls.
- #21 at [175, 21]: 2 cells, 0.396 cm³ deficit, no 3x3, 0 hulls.
- #22 at [175, 221]: 2 cells, 0.357 cm³ deficit, no 3x3, 0 hulls.
- #23 at [175, 232]: 3 cells, 0.474 cm³ deficit, no 3x3, 0 hulls.
- #24 at [179, 224]: 210 cells, 48.526 cm³ deficit, accepted, 1 hulls.
- #25 at [187, 184]: 172 cells, 19.854 cm³ deficit, accepted, 1 hulls.
- #26 at [196, 239]: 1 cells, 0.135 cm³ deficit, no 3x3, 0 hulls.
- #27 at [199, 238]: 1 cells, 0.163 cm³ deficit, no 3x3, 0 hulls.
- #28 at [201, 230]: 2 cells, 0.222 cm³ deficit, no 3x3, 0 hulls.
- #29 at [201, 237]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #30 at [203, 234]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #31 at [204, 156]: 99 cells, 26.692 cm³ deficit, no 3x3, 0 hulls.
- #32 at [205, 17]: 18 cells, 3.036 cm³ deficit, no 3x3, 0 hulls.
back: 1/4 patches, 9 hulls; skipped 0 without a hit and 6 with d>80 mm. Before {'missing': 0, 'short_cells': 8331, 'max_short_mm': 96.3864, 'phantom_cells': 911, 'max_phantom_mm': 32.2737}; after {'missing': 0, 'short_cells': 23, 'max_short_mm': 96.3864, 'phantom_cells': 911, 'max_phantom_mm': 32.2737}.

- #1 at [5, 199]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #2 at [6, 137]: 10 cells, 2.389 cm³ deficit, no 3x3, 0 hulls.
- #3 at [6, 120]: 8308 cells, 2563.911 cm³ deficit, accepted, 9 hulls.
- #4 at [234, 195]: 6 cells, 0.703 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy department label “home furniture and decor” narrowed to armchair by visual review: one seat, raised back and substantial arms.
