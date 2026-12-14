# ABO B07DBGPVMF: amazon brand – ravenna home mayes sloped nailhead sofa, pewter

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

40 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 40 → 40 (budget 64). Lost through-rays and signed premature hits: 25 → 25. Baseline covered scan area 16.2697139 of 16.3160933 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07dbb77bl`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 40 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/13 patches, 13 hulls; skipped 0 without a hit and 56 with d>80 mm. Before {'missing': 0, 'short_cells': 34607, 'max_short_mm': 176.9964, 'phantom_cells': 0, 'max_phantom_mm': 3.11}; after {'missing': 0, 'short_cells': 203, 'max_short_mm': 111.4687, 'phantom_cells': 148, 'max_phantom_mm': 5.2051}.

- #1 at [64, 43]: 31782 cells, 7004.096 cm³ deficit, accepted, 11 hulls.
- #2 at [65, 35]: 1 cells, 0.151 cm³ deficit, no 3x3, 0 hulls.
- #3 at [66, 36]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #4 at [66, 218]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #5 at [67, 37]: 2 cells, 0.240 cm³ deficit, no 3x3, 0 hulls.
- #6 at [67, 404]: 230 cells, 64.134 cm³ deficit, accepted, 1 hulls.
- #7 at [68, 39]: 2 cells, 0.242 cm³ deficit, no 3x3, 0 hulls.
- #8 at [69, 41]: 2 cells, 0.255 cm³ deficit, no 3x3, 0 hulls.
- #9 at [71, 36]: 2346 cells, 395.426 cm³ deficit, accepted, 1 hulls.
- #10 at [188, 34]: 5 cells, 0.853 cm³ deficit, no 3x3, 0 hulls.
- #11 at [195, 227]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #12 at [196, 233]: 159 cells, 39.373 cm³ deficit, no 3x3, 0 hulls.
- #13 at [196, 382]: 19 cells, 9.969 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2978, 'max_short_mm': 41.4763, 'phantom_cells': 578, 'max_phantom_mm': 16.9307}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.0886, 'phantom_cells': 704, 'max_phantom_mm': 16.9307}.

- #1 at [223, 108]: 2977 cells, 739.360 cm³ deficit, accepted, 3 hulls.
- #2 at [227, 167]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 56 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
