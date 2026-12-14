# ABO B07J4VLHFN: marchio amazon - movian, divano 2 posti modello jazz, colore bianco

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

19 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 19 → 19 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 7.9373820 of 7.9373820 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07j4vk59w`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 19 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/11 patches, 6 hulls; skipped 39 without a hit and 13 with d>80 mm. Before {'missing': 39, 'short_cells': 8539, 'max_short_mm': 119.1706, 'phantom_cells': 0, 'max_phantom_mm': 1.1614}; after {'missing': 39, 'short_cells': 235, 'max_short_mm': 119.1706, 'phantom_cells': 0, 'max_phantom_mm': 1.4905}.

- #1 at [51, 85]: 2863 cells, 366.990 cm³ deficit, accepted, 2 hulls.
- #2 at [61, 249]: 2195 cells, 270.632 cm³ deficit, accepted, 1 hulls.
- #3 at [70, 31]: 170 cells, 63.487 cm³ deficit, no 3x3, 0 hulls.
- #4 at [91, 61]: 358 cells, 38.027 cm³ deficit, accepted, 1 hulls.
- #5 at [121, 298]: 16 cells, 1.845 cm³ deficit, no 3x3, 0 hulls.
- #6 at [138, 46]: 2090 cells, 245.841 cm³ deficit, accepted, 1 hulls.
- #7 at [142, 37]: 4 cells, 0.401 cm³ deficit, no 3x3, 0 hulls.
- #8 at [144, 298]: 28 cells, 4.886 cm³ deficit, no 3x3, 0 hulls.
- #9 at [171, 52]: 798 cells, 304.048 cm³ deficit, accepted, 1 hulls.
- #10 at [174, 297]: 2 cells, 2.012 cm³ deficit, no 3x3, 0 hulls.
- #11 at [175, 33]: 2 cells, 2.097 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 8 hulls; skipped 2 without a hit and 9 with d>80 mm. Before {'missing': 2, 'short_cells': 5900, 'max_short_mm': 117.8751, 'phantom_cells': 0, 'max_phantom_mm': 0.5689}; after {'missing': 2, 'short_cells': 9, 'max_short_mm': 117.8751, 'phantom_cells': 0, 'max_phantom_mm': 3.9295}.

- #1 at [31, 96]: 5891 cells, 1589.206 cm³ deficit, accepted, 8 hulls.


## Release checks

Final proxy: 33 convex hulls including 14 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
