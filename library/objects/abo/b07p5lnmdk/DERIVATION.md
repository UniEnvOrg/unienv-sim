# ABO B07P5LNMDK: amazon brand – rivet andrews contemporary top-grain leather sofa with removable cushions, dark brown

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 15.3324982 of 15.3337652 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p8sthzg`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/19 patches, 7 hulls; skipped 1 without a hit and 45 with d>80 mm. Before {'missing': 1, 'short_cells': 24827, 'max_short_mm': 259.3159, 'phantom_cells': 0, 'max_phantom_mm': 2.1147}; after {'missing': 1, 'short_cells': 75, 'max_short_mm': 259.3159, 'phantom_cells': 8, 'max_phantom_mm': 4.5738}.

- #1 at [78, 43]: 20874 cells, 5196.619 cm³ deficit, accepted, 5 hulls.
- #2 at [79, 220]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [80, 33]: 1465 cells, 273.183 cm³ deficit, accepted, 1 hulls.
- #4 at [80, 221]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #5 at [81, 222]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #6 at [148, 51]: 2406 cells, 377.408 cm³ deficit, accepted, 1 hulls.
- #7 at [176, 37]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #8 at [177, 373]: 7 cells, 0.750 cm³ deficit, no 3x3, 0 hulls.
- #9 at [178, 379]: 1 cells, 1.058 cm³ deficit, no 3x3, 0 hulls.
- #10 at [179, 30]: 1 cells, 1.280 cm³ deficit, no 3x3, 0 hulls.
- #11 at [179, 41]: 9 cells, 1.055 cm³ deficit, no 3x3, 0 hulls.
- #12 at [179, 378]: 1 cells, 0.429 cm³ deficit, no 3x3, 0 hulls.
- #13 at [179, 385]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #14 at [180, 386]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #15 at [181, 7]: 1 cells, 1.392 cm³ deficit, no 3x3, 0 hulls.
- #16 at [181, 214]: 3 cells, 0.471 cm³ deficit, no 3x3, 0 hulls.
- #17 at [181, 375]: 1 cells, 0.312 cm³ deficit, no 3x3, 0 hulls.
- #18 at [182, 219]: 3 cells, 0.526 cm³ deficit, no 3x3, 0 hulls.
- #19 at [183, 224]: 4 cells, 0.665 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2892, 'max_short_mm': 43.4284, 'phantom_cells': 0, 'max_phantom_mm': 1.7664}; after {'missing': 0, 'short_cells': 2892, 'max_short_mm': 43.4284, 'phantom_cells': 0, 'max_phantom_mm': 1.7664}.

- #1 at [211, 123]: 2880 cells, 1115.015 cm³ deficit, remaining budget, 0 hulls.
- #2 at [218, 175]: 11 cells, 1.840 cm³ deficit, no 3x3, 0 hulls.
- #3 at [228, 148]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 55 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
