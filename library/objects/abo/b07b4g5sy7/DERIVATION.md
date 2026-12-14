# ABO B07B4G5SY7: amazon brand – rivet cliff mid-century modern round tufted velvet pouf ottoman, evergreen

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

43 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 43 → 43 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 2.7961302 of 2.8857494 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07b4fzxl1`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 43 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 16/88 patches, 21 hulls; skipped 82 without a hit and 317 with d>80 mm. Before {'missing': 82, 'short_cells': 2496, 'max_short_mm': 327.0233, 'phantom_cells': 7417, 'max_phantom_mm': 15.3721}; after {'missing': 82, 'short_cells': 971, 'max_short_mm': 327.0233, 'phantom_cells': 7417, 'max_phantom_mm': 15.3721}.

- #1 at [50, 180]: 1 cells, 0.462 cm³ deficit, no 3x3, 0 hulls.
- #2 at [51, 181]: 2 cells, 2.179 cm³ deficit, no 3x3, 0 hulls.
- #3 at [53, 5]: 65 cells, 38.963 cm³ deficit, no 3x3, 0 hulls.
- #4 at [53, 182]: 2 cells, 2.586 cm³ deficit, no 3x3, 0 hulls.
- #5 at [55, 183]: 2 cells, 2.984 cm³ deficit, no 3x3, 0 hulls.
- #6 at [57, 184]: 3 cells, 2.921 cm³ deficit, no 3x3, 0 hulls.
- #7 at [60, 185]: 2 cells, 1.691 cm³ deficit, no 3x3, 0 hulls.
- #8 at [62, 174]: 78 cells, 9.682 cm³ deficit, accepted, 1 hulls.
- #9 at [62, 186]: 2 cells, 1.972 cm³ deficit, no 3x3, 0 hulls.
- #10 at [63, 18]: 40 cells, 4.457 cm³ deficit, remaining budget, 0 hulls.
- #11 at [63, 40]: 29 cells, 3.079 cm³ deficit, remaining budget, 0 hulls.
- #12 at [64, 187]: 3 cells, 2.774 cm³ deficit, no 3x3, 0 hulls.
- #13 at [65, 64]: 2 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.
- #14 at [67, 188]: 2 cells, 2.136 cm³ deficit, no 3x3, 0 hulls.
- #15 at [69, 189]: 3 cells, 3.705 cm³ deficit, no 3x3, 0 hulls.
- #16 at [72, 190]: 3 cells, 3.283 cm³ deficit, no 3x3, 0 hulls.
- #17 at [75, 191]: 3 cells, 2.800 cm³ deficit, no 3x3, 0 hulls.
- #18 at [78, 192]: 3 cells, 2.588 cm³ deficit, no 3x3, 0 hulls.
- #19 at [81, 193]: 3 cells, 2.549 cm³ deficit, no 3x3, 0 hulls.
- #20 at [82, 173]: 132 cells, 18.203 cm³ deficit, accepted, 1 hulls.
- #21 at [83, 15]: 113 cells, 14.781 cm³ deficit, accepted, 1 hulls.
- #22 at [84, 38]: 61 cells, 6.987 cm³ deficit, accepted, 1 hulls.
- #23 at [84, 152]: 81 cells, 9.504 cm³ deficit, accepted, 1 hulls.
- #24 at [84, 187]: 41 cells, 6.959 cm³ deficit, accepted, 1 hulls.
- #25 at [87, 133]: 14 cells, 1.478 cm³ deficit, remaining budget, 0 hulls.
- #26 at [93, 193]: 39 cells, 4.853 cm³ deficit, remaining budget, 0 hulls.
- #27 at [96, 3]: 7 cells, 0.780 cm³ deficit, no 3x3, 0 hulls.
- #28 at [104, 15]: 103 cells, 13.595 cm³ deficit, accepted, 1 hulls.
- #29 at [104, 173]: 120 cells, 15.734 cm³ deficit, accepted, 1 hulls.
- #30 at [105, 151]: 106 cells, 13.053 cm³ deficit, accepted, 1 hulls.
- #31 at [106, 38]: 57 cells, 6.576 cm³ deficit, accepted, 1 hulls.
- #32 at [107, 187]: 32 cells, 3.823 cm³ deficit, remaining budget, 0 hulls.
- #33 at [108, 131]: 47 cells, 5.151 cm³ deficit, remaining budget, 0 hulls.
- #34 at [112, 5]: 51 cells, 49.840 cm³ deficit, no 3x3, 0 hulls.
- #35 at [113, 194]: 3 cells, 2.587 cm³ deficit, no 3x3, 0 hulls.
- #36 at [116, 193]: 3 cells, 2.885 cm³ deficit, no 3x3, 0 hulls.
- #37 at [120, 192]: 1 cells, 0.808 cm³ deficit, no 3x3, 0 hulls.
- #38 at [123, 191]: 1 cells, 0.911 cm³ deficit, no 3x3, 0 hulls.
- #39 at [126, 190]: 1 cells, 1.103 cm³ deficit, no 3x3, 0 hulls.
- #40 at [128, 151]: 89 cells, 10.490 cm³ deficit, accepted, 1 hulls.
- #41 at [128, 174]: 50 cells, 5.606 cm³ deficit, accepted, 1 hulls.
- #42 at [129, 18]: 38 cells, 4.238 cm³ deficit, remaining budget, 0 hulls.
- #43 at [129, 189]: 1 cells, 1.260 cm³ deficit, no 3x3, 0 hulls.
- #44 at [130, 39]: 34 cells, 3.681 cm³ deficit, remaining budget, 0 hulls.
- #45 at [130, 130]: 53 cells, 5.872 cm³ deficit, accepted, 1 hulls.
- #46 at [131, 188]: 2 cells, 1.704 cm³ deficit, no 3x3, 0 hulls.
- #47 at [134, 187]: 2 cells, 2.177 cm³ deficit, no 3x3, 0 hulls.
- #48 at [137, 186]: 1 cells, 0.991 cm³ deficit, no 3x3, 0 hulls.
- #49 at [138, 185]: 2 cells, 2.156 cm³ deficit, no 3x3, 0 hulls.
- #50 at [140, 182]: 6 cells, 7.791 cm³ deficit, no 3x3, 0 hulls.
- #51 at [144, 180]: 4 cells, 4.313 cm³ deficit, no 3x3, 0 hulls.
- #52 at [147, 179]: 1 cells, 0.890 cm³ deficit, no 3x3, 0 hulls.
- #53 at [148, 18]: 11 cells, 9.491 cm³ deficit, no 3x3, 0 hulls.
- #54 at [148, 178]: 2 cells, 1.983 cm³ deficit, no 3x3, 0 hulls.
- #55 at [150, 177]: 1 cells, 1.074 cm³ deficit, no 3x3, 0 hulls.
- #56 at [151, 152]: 60 cells, 6.668 cm³ deficit, accepted, 1 hulls.
- #57 at [151, 172]: 17 cells, 9.567 cm³ deficit, no 3x3, 0 hulls.
- #58 at [152, 22]: 33 cells, 3.885 cm³ deficit, remaining budget, 0 hulls.
- #59 at [153, 132]: 18 cells, 1.890 cm³ deficit, remaining budget, 0 hulls.
- #60 at [155, 42]: 4 cells, 0.413 cm³ deficit, no 3x3, 0 hulls.
- #61 at [156, 21]: 2 cells, 1.010 cm³ deficit, no 3x3, 0 hulls.
- #62 at [157, 41]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #63 at [158, 171]: 2 cells, 1.700 cm³ deficit, no 3x3, 0 hulls.
- #64 at [160, 170]: 1 cells, 0.892 cm³ deficit, no 3x3, 0 hulls.
- #65 at [161, 169]: 2 cells, 1.907 cm³ deficit, no 3x3, 0 hulls.
- #66 at [163, 168]: 1 cells, 1.016 cm³ deficit, no 3x3, 0 hulls.
- #67 at [164, 167]: 2 cells, 2.166 cm³ deficit, no 3x3, 0 hulls.
- #68 at [165, 30]: 1 cells, 0.815 cm³ deficit, no 3x3, 0 hulls.
- #69 at [166, 31]: 2 cells, 1.907 cm³ deficit, no 3x3, 0 hulls.
- #70 at [166, 166]: 1 cells, 1.143 cm³ deficit, no 3x3, 0 hulls.
- #71 at [167, 33]: 4 cells, 2.576 cm³ deficit, no 3x3, 0 hulls.
- #72 at [167, 165]: 2 cells, 2.389 cm³ deficit, no 3x3, 0 hulls.
- #73 at [169, 36]: 4 cells, 2.321 cm³ deficit, no 3x3, 0 hulls.
- #74 at [169, 164]: 1 cells, 1.213 cm³ deficit, no 3x3, 0 hulls.
- #75 at [170, 163]: 1 cells, 0.661 cm³ deficit, no 3x3, 0 hulls.
- #76 at [171, 39]: 58 cells, 22.352 cm³ deficit, accepted, 1 hulls.
- #77 at [171, 151]: 44 cells, 5.427 cm³ deficit, remaining budget, 0 hulls.
- #78 at [171, 162]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #79 at [173, 161]: 1 cells, 0.798 cm³ deficit, no 3x3, 0 hulls.
- #80 at [174, 160]: 1 cells, 0.279 cm³ deficit, no 3x3, 0 hulls.
- #81 at [176, 131]: 14 cells, 1.462 cm³ deficit, remaining budget, 0 hulls.
- #82 at [182, 79]: 323 cells, 143.928 cm³ deficit, accepted, 6 hulls.
- #83 at [183, 87]: 8 cells, 0.818 cm³ deficit, no 3x3, 0 hulls.
- #84 at [183, 107]: 8 cells, 0.813 cm³ deficit, no 3x3, 0 hulls.
- #85 at [186, 61]: 1 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #86 at [189, 65]: 1 cells, 0.854 cm³ deficit, no 3x3, 0 hulls.
- #87 at [190, 66]: 1 cells, 1.980 cm³ deficit, no 3x3, 0 hulls.
- #88 at [191, 68]: 1 cells, 0.674 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 21 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
