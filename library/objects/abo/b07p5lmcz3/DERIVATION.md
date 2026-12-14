# ABO B07P5LMCZ3: brown oversized cushioned armchair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 10.1022414 of 10.1022414 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b071fmsmh4`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/16 patches, 9 hulls; skipped 0 without a hit and 13 with d>80 mm. Before {'missing': 0, 'short_cells': 11409, 'max_short_mm': 153.6925, 'phantom_cells': 674, 'max_phantom_mm': 40.1913}; after {'missing': 0, 'short_cells': 57, 'max_short_mm': 153.6925, 'phantom_cells': 892, 'max_phantom_mm': 40.1913}.

- #1 at [95, 51]: 2 cells, 1.920 cm³ deficit, no 3x3, 0 hulls.
- #2 at [97, 52]: 1 cells, 0.652 cm³ deficit, no 3x3, 0 hulls.
- #3 at [100, 51]: 1 cells, 1.762 cm³ deficit, no 3x3, 0 hulls.
- #4 at [101, 84]: 4172 cells, 1303.710 cm³ deficit, accepted, 3 hulls.
- #5 at [102, 51]: 1109 cells, 307.917 cm³ deficit, accepted, 2 hulls.
- #6 at [103, 174]: 2 cells, 0.253 cm³ deficit, no 3x3, 0 hulls.
- #7 at [105, 78]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #8 at [106, 80]: 2 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #9 at [164, 127]: 106 cells, 14.645 cm³ deficit, accepted, 1 hulls.
- #10 at [167, 173]: 5 cells, 0.516 cm³ deficit, no 3x3, 0 hulls.
- #11 at [175, 128]: 144 cells, 19.239 cm³ deficit, accepted, 1 hulls.
- #12 at [181, 66]: 12 cells, 1.336 cm³ deficit, no 3x3, 0 hulls.
- #13 at [181, 167]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #14 at [184, 12]: 23 cells, 13.116 cm³ deficit, no 3x3, 0 hulls.
- #15 at [184, 10]: 5814 cells, 1224.327 cm³ deficit, accepted, 2 hulls.
- #16 at [187, 11]: 1 cells, 1.027 cm³ deficit, no 3x3, 0 hulls.
back: 0/6 patches, 0 hulls; skipped 0 without a hit and 4 with d>80 mm. Before {'missing': 0, 'short_cells': 8281, 'max_short_mm': 205.369, 'phantom_cells': 553, 'max_phantom_mm': 59.7025}; after {'missing': 0, 'short_cells': 8281, 'max_short_mm': 205.369, 'phantom_cells': 553, 'max_phantom_mm': 59.7025}.

- #1 at [18, 127]: 8269 cells, 3836.929 cm³ deficit, remaining budget, 0 hulls.
- #2 at [20, 127]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #3 at [21, 126]: 1 cells, 0.222 cm³ deficit, no 3x3, 0 hulls.
- #4 at [51, 114]: 1 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #5 at [212, 126]: 4 cells, 1.220 cm³ deficit, no 3x3, 0 hulls.
- #6 at [215, 128]: 1 cells, 0.434 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 57 convex hulls including 9 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
