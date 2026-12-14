# ABO B0831XJQMC: amazon brand – stone & beam lyon upholstered sofa couch, steel

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 13 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 19.0173208 of 19.0173208 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0831y2ysc`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/23 patches, 0 hulls; skipped 0 without a hit and 173 with d>80 mm. Before {'missing': 0, 'short_cells': 8970, 'max_short_mm': 315.7172, 'phantom_cells': 15718, 'max_phantom_mm': 56.2467}; after {'missing': 0, 'short_cells': 8970, 'max_short_mm': 315.7172, 'phantom_cells': 15718, 'max_phantom_mm': 56.2467}.

- #1 at [68, 284]: 881 cells, 199.271 cm³ deficit, remaining budget, 0 hulls.
- #2 at [69, 176]: 7 cells, 1.033 cm³ deficit, no 3x3, 0 hulls.
- #3 at [70, 47]: 1787 cells, 347.887 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [70, 410]: 1281 cells, 282.484 cm³ deficit, no feasible cut, 0 hulls.
- #5 at [71, 158]: 1246 cells, 317.324 cm³ deficit, remaining budget, 0 hulls.
- #6 at [72, 58]: 60 cells, 6.601 cm³ deficit, remaining budget, 0 hulls.
- #7 at [77, 186]: 35 cells, 3.804 cm³ deficit, remaining budget, 0 hulls.
- #8 at [77, 313]: 37 cells, 3.983 cm³ deficit, remaining budget, 0 hulls.
- #9 at [112, 305]: 8 cells, 0.844 cm³ deficit, no 3x3, 0 hulls.
- #10 at [114, 313]: 31 cells, 3.272 cm³ deficit, remaining budget, 0 hulls.
- #11 at [117, 62]: 5 cells, 0.505 cm³ deficit, no 3x3, 0 hulls.
- #12 at [118, 190]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #13 at [119, 292]: 346 cells, 127.717 cm³ deficit, no feasible cut, 0 hulls.
- #14 at [153, 178]: 1538 cells, 273.796 cm³ deficit, remaining budget, 0 hulls.
- #15 at [156, 305]: 1490 cells, 263.842 cm³ deficit, remaining budget, 0 hulls.
- #16 at [179, 429]: 4 cells, 5.747 cm³ deficit, no 3x3, 0 hulls.
- #17 at [186, 426]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #18 at [190, 62]: 13 cells, 5.675 cm³ deficit, no 3x3, 0 hulls.
- #19 at [190, 151]: 2 cells, 0.539 cm³ deficit, no 3x3, 0 hulls.
- #20 at [190, 188]: 10 cells, 4.737 cm³ deficit, no 3x3, 0 hulls.
- #21 at [190, 278]: 2 cells, 0.551 cm³ deficit, no 3x3, 0 hulls.
- #22 at [190, 314]: 10 cells, 4.664 cm³ deficit, no 3x3, 0 hulls.
- #23 at [190, 404]: 2 cells, 0.537 cm³ deficit, no 3x3, 0 hulls.
back: 3/9 patches, 16 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 13261, 'max_short_mm': 40.5, 'phantom_cells': 2, 'max_phantom_mm': 4.2956}; after {'missing': 3, 'short_cells': 66, 'max_short_mm': 40.5, 'phantom_cells': 36, 'max_phantom_mm': 7.2672}.

- #1 at [36, 122]: 4436 cells, 1539.286 cm³ deficit, accepted, 1 hulls.
- #2 at [136, 183]: 21 cells, 2.326 cm³ deficit, no 3x3, 0 hulls.
- #3 at [174, 173]: 16 cells, 2.219 cm³ deficit, no 3x3, 0 hulls.
- #4 at [175, 113]: 4168 cells, 1602.084 cm³ deficit, accepted, 5 hulls.
- #5 at [176, 169]: 4 cells, 0.408 cm³ deficit, no 3x3, 0 hulls.
- #6 at [265, 183]: 24 cells, 3.749 cm³ deficit, no 3x3, 0 hulls.
- #7 at [302, 131]: 14 cells, 12.330 cm³ deficit, no 3x3, 0 hulls.
- #8 at [303, 113]: 4574 cells, 1548.819 cm³ deficit, accepted, 10 hulls.
- #9 at [362, 186]: 4 cells, 0.446 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
