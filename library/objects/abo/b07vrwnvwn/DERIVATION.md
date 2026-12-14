# ABO B07VRWNVWN: marque amazon - movian morat - canapé 3 places, gris

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 14 → 14 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.7339550 of 14.7423395 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vpnyfj8`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 14 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 12/28 patches, 14 hulls; skipped 0 without a hit and 63 with d>80 mm. Before {'missing': 0, 'short_cells': 17293, 'max_short_mm': 155.5892, 'phantom_cells': 0, 'max_phantom_mm': 2.6588}; after {'missing': 0, 'short_cells': 254, 'max_short_mm': 143.651, 'phantom_cells': 3, 'max_phantom_mm': 4.9432}.

- #1 at [58, 32]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #2 at [58, 152]: 1065 cells, 266.898 cm³ deficit, accepted, 2 hulls.
- #3 at [58, 274]: 364 cells, 187.591 cm³ deficit, accepted, 2 hulls.
- #4 at [58, 280]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #5 at [59, 31]: 1069 cells, 144.839 cm³ deficit, accepted, 1 hulls.
- #6 at [60, 157]: 3 cells, 0.364 cm³ deficit, no 3x3, 0 hulls.
- #7 at [61, 147]: 2 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #8 at [64, 75]: 4731 cells, 672.193 cm³ deficit, accepted, 1 hulls.
- #9 at [64, 214]: 3496 cells, 430.675 cm³ deficit, accepted, 1 hulls.
- #10 at [66, 343]: 1824 cells, 205.110 cm³ deficit, accepted, 1 hulls.
- #11 at [71, 380]: 1185 cells, 161.790 cm³ deficit, accepted, 1 hulls.
- #12 at [105, 295]: 1690 cells, 200.622 cm³ deficit, accepted, 1 hulls.
- #13 at [106, 46]: 891 cells, 102.273 cm³ deficit, accepted, 1 hulls.
- #14 at [117, 171]: 440 cells, 48.960 cm³ deficit, accepted, 1 hulls.
- #15 at [121, 282]: 151 cells, 16.220 cm³ deficit, accepted, 1 hulls.
- #16 at [161, 46]: 72 cells, 7.819 cm³ deficit, accepted, 1 hulls.
- #17 at [164, 171]: 19 cells, 1.992 cm³ deficit, no 3x3, 0 hulls.
- #18 at [165, 400]: 6 cells, 0.679 cm³ deficit, no 3x3, 0 hulls.
- #19 at [173, 348]: 57 cells, 9.031 cm³ deficit, no 3x3, 0 hulls.
- #20 at [174, 33]: 5 cells, 0.515 cm³ deficit, no 3x3, 0 hulls.
- #21 at [174, 157]: 6 cells, 0.629 cm³ deficit, no 3x3, 0 hulls.
- #22 at [174, 282]: 5 cells, 0.531 cm³ deficit, no 3x3, 0 hulls.
- #23 at [175, 76]: 92 cells, 26.992 cm³ deficit, no 3x3, 0 hulls.
- #24 at [175, 224]: 49 cells, 8.050 cm³ deficit, no 3x3, 0 hulls.
- #25 at [176, 36]: 1 cells, 0.465 cm³ deficit, no 3x3, 0 hulls.
- #26 at [176, 160]: 1 cells, 0.440 cm³ deficit, no 3x3, 0 hulls.
- #27 at [176, 285]: 1 cells, 0.436 cm³ deficit, no 3x3, 0 hulls.
- #28 at [176, 303]: 3 cells, 1.150 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3179, 'max_short_mm': 15.6804, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.1148, 'phantom_cells': 0, 'max_phantom_mm': 1.3023}.

- #1 at [156, 96]: 3179 cells, 638.802 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 29 convex hulls including 15 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
