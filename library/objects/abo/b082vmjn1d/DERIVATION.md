# ABO B082VMJN1D: amazon brand – stone & beam westview extra-deep down-filled leather loveseat sofa couch, dark grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

29 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 29 → 29 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 14.4447883 of 14.4447883 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b082vldsgl`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 29 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/5 patches, 1 hulls; skipped 0 without a hit and 40 with d>80 mm. Before {'missing': 0, 'short_cells': 31777, 'max_short_mm': 167.4753, 'phantom_cells': 0, 'max_phantom_mm': 1.8193}; after {'missing': 0, 'short_cells': 31743, 'max_short_mm': 167.4753, 'phantom_cells': 0, 'max_phantom_mm': 1.8193}.

- #1 at [85, 41]: 31691 cells, 7606.454 cm³ deficit, remaining budget, 0 hulls.
- #2 at [192, 198]: 9 cells, 1.017 cm³ deficit, no 3x3, 0 hulls.
- #3 at [201, 41]: 2 cells, 0.691 cm³ deficit, no 3x3, 0 hulls.
- #4 at [202, 42]: 34 cells, 7.444 cm³ deficit, accepted, 1 hulls.
- #5 at [202, 342]: 1 cells, 0.180 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 0 without a hit and 3 with d>80 mm. Before {'missing': 0, 'short_cells': 7527, 'max_short_mm': 156.5472, 'phantom_cells': 0, 'max_phantom_mm': 1.1725}; after {'missing': 0, 'short_cells': 7527, 'max_short_mm': 156.5472, 'phantom_cells': 0, 'max_phantom_mm': 1.1725}.

- #1 at [41, 112]: 7515 cells, 3329.923 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [193, 138]: 2 cells, 0.282 cm³ deficit, no 3x3, 0 hulls.
- #3 at [285, 156]: 7 cells, 0.863 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 30 convex hulls including 1 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The listing colour is “Dark Grey”; annotation describes the dark brown leather in the scan texture and both renderers.
