# ABO B07VKM698C: amazonbasics - canapé convertible 3 places, gris clair de lune

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

9 bounded convex pieces. Connected components subdivided by 3 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 9 → 9 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 7.2742612 of 7.2752555 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vn7936w`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 9 unchanged existing pieces + 49 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 21/26 patches, 28 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 14222, 'max_short_mm': 70.2189, 'phantom_cells': 1779, 'max_phantom_mm': 25.1028}; after {'missing': 0, 'short_cells': 127, 'max_short_mm': 70.2189, 'phantom_cells': 1899, 'max_phantom_mm': 25.1028}.

- #1 at [51, 4]: 4 cells, 3.115 cm³ deficit, no 3x3, 0 hulls.
- #2 at [53, 3]: 1397 cells, 291.729 cm³ deficit, accepted, 2 hulls.
- #3 at [53, 12]: 109 cells, 16.220 cm³ deficit, accepted, 2 hulls.
- #4 at [53, 63]: 146 cells, 26.095 cm³ deficit, accepted, 1 hulls.
- #5 at [53, 127]: 36 cells, 5.553 cm³ deficit, accepted, 1 hulls.
- #6 at [53, 222]: 41 cells, 6.421 cm³ deficit, accepted, 1 hulls.
- #7 at [53, 245]: 316 cells, 47.591 cm³ deficit, accepted, 2 hulls.
- #8 at [53, 303]: 229 cells, 32.411 cm³ deficit, accepted, 2 hulls.
- #9 at [53, 359]: 1 cells, 0.250 cm³ deficit, no 3x3, 0 hulls.
- #10 at [54, 306]: 3333 cells, 586.304 cm³ deficit, accepted, 3 hulls.
- #11 at [57, 226]: 5 cells, 0.502 cm³ deficit, no 3x3, 0 hulls.
- #12 at [64, 25]: 4553 cells, 739.167 cm³ deficit, accepted, 2 hulls.
- #13 at [64, 203]: 579 cells, 68.641 cm³ deficit, accepted, 1 hulls.
- #14 at [64, 245]: 868 cells, 116.504 cm³ deficit, accepted, 1 hulls.
- #15 at [67, 128]: 393 cells, 43.364 cm³ deficit, accepted, 1 hulls.
- #16 at [90, 140]: 158 cells, 18.312 cm³ deficit, accepted, 1 hulls.
- #17 at [110, 123]: 855 cells, 111.774 cm³ deficit, accepted, 1 hulls.
- #18 at [113, 210]: 60 cells, 6.225 cm³ deficit, accepted, 1 hulls.
- #19 at [113, 248]: 380 cells, 42.044 cm³ deficit, accepted, 1 hulls.
- #20 at [148, 251]: 218 cells, 24.977 cm³ deficit, accepted, 1 hulls.
- #21 at [149, 307]: 73 cells, 8.077 cm³ deficit, accepted, 1 hulls.
- #22 at [152, 26]: 102 cells, 11.893 cm³ deficit, accepted, 1 hulls.
- #23 at [152, 66]: 166 cells, 19.445 cm³ deficit, accepted, 1 hulls.
- #24 at [154, 306]: 95 cells, 12.040 cm³ deficit, accepted, 1 hulls.
- #25 at [155, 249]: 99 cells, 12.058 cm³ deficit, no 3x3, 0 hulls.
- #26 at [156, 226]: 6 cells, 0.607 cm³ deficit, no 3x3, 0 hulls.
back: 12/18 patches, 21 hulls; skipped 6 without a hit and 3 with d>80 mm. Before {'missing': 6, 'short_cells': 7734, 'max_short_mm': 89.3622, 'phantom_cells': 324, 'max_phantom_mm': 9.707}; after {'missing': 6, 'short_cells': 75, 'max_short_mm': 89.3622, 'phantom_cells': 342, 'max_phantom_mm': 9.707}.

- #1 at [4, 98]: 1747 cells, 424.189 cm³ deficit, accepted, 10 hulls.
- #2 at [35, 131]: 240 cells, 26.829 cm³ deficit, accepted, 1 hulls.
- #3 at [81, 126]: 508 cells, 57.814 cm³ deficit, accepted, 1 hulls.
- #4 at [89, 111]: 16 cells, 1.702 cm³ deficit, no 3x3, 0 hulls.
- #5 at [129, 125]: 482 cells, 52.378 cm³ deficit, accepted, 1 hulls.
- #6 at [142, 111]: 30 cells, 3.240 cm³ deficit, no 3x3, 0 hulls.
- #7 at [164, 110]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #8 at [185, 154]: 172 cells, 26.941 cm³ deficit, accepted, 1 hulls.
- #9 at [191, 122]: 933 cells, 119.191 cm³ deficit, accepted, 1 hulls.
- #10 at [203, 111]: 45 cells, 4.892 cm³ deficit, accepted, 1 hulls.
- #11 at [226, 110]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #12 at [243, 116]: 3107 cells, 564.023 cm³ deficit, accepted, 1 hulls.
- #13 at [244, 154]: 168 cells, 28.668 cm³ deficit, accepted, 1 hulls.
- #14 at [253, 110]: 117 cells, 13.683 cm³ deficit, accepted, 1 hulls.
- #15 at [304, 155]: 105 cells, 17.560 cm³ deficit, accepted, 1 hulls.
- #16 at [315, 110]: 21 cells, 2.221 cm³ deficit, no 3x3, 0 hulls.
- #17 at [329, 109]: 2 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.
- #18 at [348, 103]: 35 cells, 3.904 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 58 convex hulls including 49 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
