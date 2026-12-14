# ABO B07QCMBHLJ: amazon brand – stone & beam anne marie contemporary sofa couch, charcoal

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 17 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 7 → 7. Baseline covered scan area 18.0638946 of 18.0638946 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qcmb78s`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/55 patches, 5 hulls; skipped 8 without a hit and 20 with d>80 mm. Before {'missing': 8, 'short_cells': 13631, 'max_short_mm': 206.0478, 'phantom_cells': 1160, 'max_phantom_mm': 197.1975}; after {'missing': 8, 'short_cells': 5993, 'max_short_mm': 206.0478, 'phantom_cells': 1164, 'max_phantom_mm': 197.1975}.

- #1 at [76, 294]: 1 cells, 0.441 cm³ deficit, no 3x3, 0 hulls.
- #2 at [80, 242]: 2395 cells, 512.440 cm³ deficit, accepted, 4 hulls.
- #3 at [81, 167]: 214 cells, 148.553 cm³ deficit, remaining budget, 0 hulls.
- #4 at [83, 156]: 611 cells, 90.192 cm³ deficit, remaining budget, 0 hulls.
- #5 at [85, 176]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #6 at [86, 177]: 2 cells, 0.249 cm³ deficit, no 3x3, 0 hulls.
- #7 at [88, 172]: 5243 cells, 806.610 cm³ deficit, accepted, 1 hulls.
- #8 at [89, 68]: 1490 cells, 178.707 cm³ deficit, remaining budget, 0 hulls.
- #9 at [89, 300]: 201 cells, 23.069 cm³ deficit, remaining budget, 0 hulls.
- #10 at [92, 264]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #11 at [93, 204]: 504 cells, 68.285 cm³ deficit, remaining budget, 0 hulls.
- #12 at [93, 380]: 53 cells, 5.468 cm³ deficit, remaining budget, 0 hulls.
- #13 at [109, 312]: 1296 cells, 161.200 cm³ deficit, remaining budget, 0 hulls.
- #14 at [113, 405]: 5 cells, 0.502 cm³ deficit, no 3x3, 0 hulls.
- #15 at [163, 32]: 4 cells, 3.780 cm³ deficit, no 3x3, 0 hulls.
- #16 at [163, 430]: 6 cells, 2.241 cm³ deficit, no 3x3, 0 hulls.
- #17 at [164, 29]: 1 cells, 0.979 cm³ deficit, no 3x3, 0 hulls.
- #18 at [165, 4]: 4 cells, 1.605 cm³ deficit, no 3x3, 0 hulls.
- #19 at [165, 437]: 1 cells, 0.319 cm³ deficit, no 3x3, 0 hulls.
- #20 at [165, 456]: 6 cells, 2.135 cm³ deficit, no 3x3, 0 hulls.
- #21 at [166, 9]: 21 cells, 15.011 cm³ deficit, no 3x3, 0 hulls.
- #22 at [166, 438]: 21 cells, 10.359 cm³ deficit, no 3x3, 0 hulls.
- #23 at [169, 176]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #24 at [170, 34]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #25 at [170, 430]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #26 at [172, 6]: 4 cells, 0.532 cm³ deficit, no 3x3, 0 hulls.
- #27 at [172, 456]: 1 cells, 0.139 cm³ deficit, no 3x3, 0 hulls.
- #28 at [175, 5]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #29 at [175, 352]: 4 cells, 0.401 cm³ deficit, no 3x3, 0 hulls.
- #30 at [179, 456]: 31 cells, 3.744 cm³ deficit, remaining budget, 0 hulls.
- #31 at [181, 8]: 289 cells, 48.936 cm³ deficit, remaining budget, 0 hulls.
- #32 at [184, 161]: 16 cells, 1.779 cm³ deficit, no 3x3, 0 hulls.
- #33 at [189, 460]: 3 cells, 0.643 cm³ deficit, no 3x3, 0 hulls.
- #34 at [191, 450]: 23 cells, 2.550 cm³ deficit, remaining budget, 0 hulls.
- #35 at [193, 46]: 92 cells, 11.000 cm³ deficit, remaining budget, 0 hulls.
- #36 at [193, 180]: 50 cells, 5.662 cm³ deficit, remaining budget, 0 hulls.
- #37 at [194, 5]: 1 cells, 0.146 cm³ deficit, no 3x3, 0 hulls.
- #38 at [194, 52]: 373 cells, 56.141 cm³ deficit, remaining budget, 0 hulls.
- #39 at [194, 211]: 2 cells, 0.200 cm³ deficit, no 3x3, 0 hulls.
- #40 at [194, 213]: 166 cells, 22.816 cm³ deficit, remaining budget, 0 hulls.
- #41 at [194, 459]: 3 cells, 0.446 cm³ deficit, no 3x3, 0 hulls.
- #42 at [195, 175]: 3 cells, 0.338 cm³ deficit, no 3x3, 0 hulls.
- #43 at [195, 306]: 378 cells, 48.381 cm³ deficit, remaining budget, 0 hulls.
- #44 at [195, 428]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #45 at [197, 165]: 1 cells, 1.420 cm³ deficit, no 3x3, 0 hulls.
- #46 at [197, 299]: 1 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #47 at [197, 458]: 1 cells, 0.190 cm³ deficit, no 3x3, 0 hulls.
- #48 at [198, 301]: 1 cells, 0.288 cm³ deficit, no 3x3, 0 hulls.
- #49 at [198, 430]: 45 cells, 7.145 cm³ deficit, remaining budget, 0 hulls.
- #50 at [198, 456]: 1 cells, 0.194 cm³ deficit, no 3x3, 0 hulls.
- #51 at [199, 11]: 3 cells, 0.479 cm³ deficit, no 3x3, 0 hulls.
- #52 at [199, 289]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #53 at [199, 315]: 4 cells, 0.588 cm³ deficit, no 3x3, 0 hulls.
- #54 at [200, 18]: 19 cells, 2.986 cm³ deficit, no 3x3, 0 hulls.
- #55 at [200, 333]: 9 cells, 4.985 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 11 hulls; skipped 0 without a hit and 7 with d>80 mm. Before {'missing': 0, 'short_cells': 7799, 'max_short_mm': 227.365, 'phantom_cells': 282, 'max_phantom_mm': 60.643}; after {'missing': 0, 'short_cells': 21, 'max_short_mm': 227.365, 'phantom_cells': 282, 'max_phantom_mm': 60.643}.

- #1 at [172, 123]: 2 cells, 0.235 cm³ deficit, no 3x3, 0 hulls.
- #2 at [172, 117]: 3724 cells, 1207.741 cm³ deficit, accepted, 8 hulls.
- #3 at [296, 117]: 4054 cells, 1268.275 cm³ deficit, accepted, 3 hulls.
- #4 at [385, 190]: 11 cells, 1.207 cm³ deficit, no 3x3, 0 hulls.
- #5 at [457, 131]: 1 cells, 0.152 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
