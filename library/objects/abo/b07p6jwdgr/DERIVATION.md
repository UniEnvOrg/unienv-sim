# ABO B07P6JWDGR: amazon brand – rivet andrews contemporary sofa with removable cushions, light grey

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

40 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 40 → 40 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 15.1047176 of 15.1047176 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p8sthzg`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 40 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/18 patches, 7 hulls; skipped 24 without a hit and 28 with d>80 mm. Before {'missing': 24, 'short_cells': 21984, 'max_short_mm': 203.0367, 'phantom_cells': 34, 'max_phantom_mm': 5.1995}; after {'missing': 24, 'short_cells': 391, 'max_short_mm': 203.0367, 'phantom_cells': 34, 'max_phantom_mm': 5.1995}.

- #1 at [68, 42]: 111 cells, 11.564 cm³ deficit, accepted, 1 hulls.
- #2 at [69, 145]: 2822 cells, 411.837 cm³ deficit, accepted, 1 hulls.
- #3 at [69, 333]: 2563 cells, 327.432 cm³ deficit, accepted, 1 hulls.
- #4 at [79, 48]: 8514 cells, 1393.206 cm³ deficit, accepted, 1 hulls.
- #5 at [79, 219]: 5991 cells, 1044.669 cm³ deficit, accepted, 1 hulls.
- #6 at [90, 33]: 128 cells, 94.011 cm³ deficit, no 3x3, 0 hulls.
- #7 at [109, 207]: 99 cells, 27.430 cm³ deficit, no 3x3, 0 hulls.
- #8 at [125, 211]: 344 cells, 44.845 cm³ deficit, accepted, 1 hulls.
- #9 at [151, 37]: 36 cells, 3.796 cm³ deficit, no 3x3, 0 hulls.
- #10 at [168, 245]: 1254 cells, 171.227 cm³ deficit, accepted, 1 hulls.
- #11 at [177, 381]: 1 cells, 0.596 cm³ deficit, no 3x3, 0 hulls.
- #12 at [179, 206]: 3 cells, 2.573 cm³ deficit, no 3x3, 0 hulls.
- #13 at [180, 380]: 1 cells, 0.583 cm³ deficit, no 3x3, 0 hulls.
- #14 at [186, 197]: 1 cells, 0.396 cm³ deficit, no 3x3, 0 hulls.
- #15 at [187, 306]: 47 cells, 21.382 cm³ deficit, no 3x3, 0 hulls.
- #16 at [187, 346]: 21 cells, 14.083 cm³ deficit, no 3x3, 0 hulls.
- #17 at [188, 60]: 8 cells, 7.678 cm³ deficit, no 3x3, 0 hulls.
- #18 at [188, 90]: 12 cells, 11.916 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 6 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 3903, 'max_short_mm': 43.1464, 'phantom_cells': 104, 'max_phantom_mm': 13.7866}; after {'missing': 2, 'short_cells': 0, 'max_short_mm': 3.9631, 'phantom_cells': 104, 'max_phantom_mm': 13.7866}.

- #1 at [34, 109]: 3903 cells, 1092.527 cm³ deficit, accepted, 6 hulls.


## Release checks

Final proxy: 53 convex hulls including 13 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
