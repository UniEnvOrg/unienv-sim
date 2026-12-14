# ABO B07QFP4M4D: amazon brand – stone & beam elizabeth contemporary sofa couch, blue

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 11 → 11. Baseline covered scan area 16.5992697 of 16.5992697 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qcmbhn2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/66 patches, 1 hulls; skipped 0 without a hit and 11 with d>80 mm. Before {'missing': 0, 'short_cells': 16046, 'max_short_mm': 151.1218, 'phantom_cells': 449, 'max_phantom_mm': 33.2235}; after {'missing': 0, 'short_cells': 11828, 'max_short_mm': 151.1218, 'phantom_cells': 449, 'max_phantom_mm': 33.2235}.

- #1 at [61, 275]: 1 cells, 0.170 cm³ deficit, no 3x3, 0 hulls.
- #2 at [64, 224]: 2640 cells, 431.675 cm³ deficit, remaining budget, 0 hulls.
- #3 at [64, 273]: 147 cells, 87.085 cm³ deficit, no 3x3, 0 hulls.
- #4 at [65, 321]: 1609 cells, 269.702 cm³ deficit, remaining budget, 0 hulls.
- #5 at [66, 39]: 113 cells, 12.724 cm³ deficit, remaining budget, 0 hulls.
- #6 at [66, 279]: 319 cells, 48.691 cm³ deficit, remaining budget, 0 hulls.
- #7 at [67, 59]: 2249 cells, 367.345 cm³ deficit, remaining budget, 0 hulls.
- #8 at [67, 154]: 689 cells, 148.002 cm³ deficit, remaining budget, 0 hulls.
- #9 at [76, 50]: 88 cells, 9.157 cm³ deficit, remaining budget, 0 hulls.
- #10 at [79, 196]: 203 cells, 25.012 cm³ deficit, remaining budget, 0 hulls.
- #11 at [84, 171]: 979 cells, 123.865 cm³ deficit, remaining budget, 0 hulls.
- #12 at [101, 35]: 2 cells, 0.479 cm³ deficit, no 3x3, 0 hulls.
- #13 at [115, 165]: 4218 cells, 697.839 cm³ deficit, accepted, 1 hulls.
- #14 at [131, 38]: 3 cells, 0.318 cm³ deficit, no 3x3, 0 hulls.
- #15 at [131, 74]: 205 cells, 24.596 cm³ deficit, remaining budget, 0 hulls.
- #16 at [131, 321]: 199 cells, 24.181 cm³ deficit, remaining budget, 0 hulls.
- #17 at [139, 60]: 210 cells, 23.555 cm³ deficit, remaining budget, 0 hulls.
- #18 at [143, 295]: 14 cells, 1.432 cm³ deficit, no 3x3, 0 hulls.
- #19 at [144, 281]: 136 cells, 20.830 cm³ deficit, remaining budget, 0 hulls.
- #20 at [145, 155]: 7 cells, 0.762 cm³ deficit, no 3x3, 0 hulls.
- #21 at [145, 280]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #22 at [149, 324]: 367 cells, 39.286 cm³ deficit, remaining budget, 0 hulls.
- #23 at [155, 78]: 285 cells, 30.932 cm³ deficit, remaining budget, 0 hulls.
- #24 at [156, 32]: 6 cells, 1.104 cm³ deficit, no 3x3, 0 hulls.
- #25 at [156, 369]: 211 cells, 28.213 cm³ deficit, remaining budget, 0 hulls.
- #26 at [158, 2]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #27 at [160, 143]: 102 cells, 14.513 cm³ deficit, remaining budget, 0 hulls.
- #28 at [162, 134]: 11 cells, 1.125 cm³ deficit, no 3x3, 0 hulls.
- #29 at [162, 428]: 9 cells, 0.999 cm³ deficit, no 3x3, 0 hulls.
- #30 at [163, 5]: 277 cells, 43.025 cm³ deficit, remaining budget, 0 hulls.
- #31 at [163, 417]: 19 cells, 2.104 cm³ deficit, remaining budget, 0 hulls.
- #32 at [166, 24]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #33 at [170, 413]: 150 cells, 21.659 cm³ deficit, remaining budget, 0 hulls.
- #34 at [172, 153]: 17 cells, 8.244 cm³ deficit, no 3x3, 0 hulls.
- #35 at [173, 33]: 171 cells, 21.068 cm³ deficit, remaining budget, 0 hulls.
- #36 at [175, 407]: 36 cells, 5.727 cm³ deficit, remaining budget, 0 hulls.
- #37 at [177, 2]: 2 cells, 0.337 cm³ deficit, no 3x3, 0 hulls.
- #38 at [178, 296]: 27 cells, 2.890 cm³ deficit, remaining budget, 0 hulls.
- #39 at [178, 429]: 2 cells, 0.324 cm³ deficit, no 3x3, 0 hulls.
- #40 at [181, 149]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #41 at [182, 73]: 95 cells, 11.806 cm³ deficit, no 3x3, 0 hulls.
- #42 at [182, 161]: 2 cells, 0.227 cm³ deficit, no 3x3, 0 hulls.
- #43 at [183, 152]: 1 cells, 0.622 cm³ deficit, no 3x3, 0 hulls.
- #44 at [183, 321]: 11 cells, 1.129 cm³ deficit, no 3x3, 0 hulls.
- #45 at [183, 369]: 32 cells, 3.690 cm³ deficit, no 3x3, 0 hulls.
- #46 at [184, 5]: 1 cells, 0.240 cm³ deficit, no 3x3, 0 hulls.
- #47 at [184, 48]: 13 cells, 1.398 cm³ deficit, no 3x3, 0 hulls.
- #48 at [184, 150]: 1 cells, 0.243 cm³ deficit, no 3x3, 0 hulls.
- #49 at [184, 281]: 1 cells, 0.273 cm³ deficit, no 3x3, 0 hulls.
- #50 at [184, 426]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #51 at [185, 7]: 20 cells, 3.238 cm³ deficit, no 3x3, 0 hulls.
- #52 at [185, 137]: 12 cells, 2.035 cm³ deficit, no 3x3, 0 hulls.
- #53 at [185, 272]: 1 cells, 0.290 cm³ deficit, no 3x3, 0 hulls.
- #54 at [185, 283]: 9 cells, 2.605 cm³ deficit, no 3x3, 0 hulls.
- #55 at [185, 405]: 26 cells, 7.349 cm³ deficit, no 3x3, 0 hulls.
- #56 at [186, 63]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
- #57 at [186, 116]: 18 cells, 4.316 cm³ deficit, no 3x3, 0 hulls.
- #58 at [186, 162]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #59 at [186, 269]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #60 at [186, 299]: 11 cells, 1.719 cm³ deficit, no 3x3, 0 hulls.
- #61 at [186, 368]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.
- #62 at [187, 47]: 6 cells, 0.861 cm³ deficit, no 3x3, 0 hulls.
- #63 at [187, 96]: 20 cells, 11.887 cm³ deficit, no 3x3, 0 hulls.
- #64 at [187, 316]: 16 cells, 3.557 cm³ deficit, no 3x3, 0 hulls.
- #65 at [187, 381]: 4 cells, 0.515 cm³ deficit, no 3x3, 0 hulls.
- #66 at [187, 389]: 2 cells, 0.404 cm³ deficit, no 3x3, 0 hulls.
back: 1/4 patches, 15 hulls; skipped 24 without a hit and 63 with d>80 mm. Before {'missing': 24, 'short_cells': 6582, 'max_short_mm': 122.0556, 'phantom_cells': 37, 'max_phantom_mm': 12.0004}; after {'missing': 24, 'short_cells': 3284, 'max_short_mm': 122.0556, 'phantom_cells': 37, 'max_phantom_mm': 12.0004}.

- #1 at [158, 120]: 3201 cells, 1026.390 cm³ deficit, remaining budget, 0 hulls.
- #2 at [274, 125]: 19 cells, 11.068 cm³ deficit, no 3x3, 0 hulls.
- #3 at [274, 120]: 3295 cells, 1336.608 cm³ deficit, accepted, 15 hulls.
- #4 at [414, 155]: 4 cells, 7.468 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
