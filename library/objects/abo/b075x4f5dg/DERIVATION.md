# ABO B075X4F5DG: amazon brand – rivet lawson modern angled sofa, blue eclipse

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 21 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.0222038 of 10.0222038 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x43fd2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/11 patches, 14 hulls; skipped 0 without a hit and 3 with d>80 mm. Before {'missing': 0, 'short_cells': 28085, 'max_short_mm': 185.6651, 'phantom_cells': 35, 'max_phantom_mm': 6.6992}; after {'missing': 0, 'short_cells': 22698, 'max_short_mm': 185.6651, 'phantom_cells': 35, 'max_phantom_mm': 6.6992}.

- #1 at [44, 2]: 2240 cells, 724.904 cm³ deficit, accepted, 5 hulls.
- #2 at [44, 369]: 2336 cells, 850.831 cm³ deficit, accepted, 6 hulls.
- #3 at [57, 27]: 22512 cells, 4638.809 cm³ deficit, remaining budget, 0 hulls.
- #4 at [93, 93]: 132 cells, 13.861 cm³ deficit, remaining budget, 0 hulls.
- #5 at [93, 264]: 133 cells, 13.959 cm³ deficit, accepted, 1 hulls.
- #6 at [132, 73]: 338 cells, 39.313 cm³ deficit, accepted, 1 hulls.
- #7 at [132, 244]: 339 cells, 39.416 cm³ deficit, accepted, 1 hulls.
- #8 at [152, 172]: 16 cells, 1.715 cm³ deficit, remaining budget, 0 hulls.
- #9 at [168, 207]: 34 cells, 3.645 cm³ deficit, remaining budget, 0 hulls.
- #10 at [168, 226]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #11 at [170, 368]: 1 cells, 0.237 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5957, 'max_short_mm': 37.0706, 'phantom_cells': 560, 'max_phantom_mm': 6.9297}; after {'missing': 0, 'short_cells': 112, 'max_short_mm': 5.9855, 'phantom_cells': 560, 'max_phantom_mm': 6.9297}.

- #1 at [10, 123]: 1500 cells, 338.527 cm³ deficit, accepted, 1 hulls.
- #2 at [236, 123]: 4345 cells, 915.988 cm³ deficit, accepted, 1 hulls.
- #3 at [237, 164]: 110 cells, 14.494 cm³ deficit, no 3x3, 0 hulls.
- #4 at [360, 166]: 2 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
