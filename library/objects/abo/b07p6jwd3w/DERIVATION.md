# ABO B07P6JWD3W: charcoal oversized cushioned armchair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

47 bounded convex pieces. Connected components subdivided by 23 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 47 → 47 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 9.8297620 of 9.8297620 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b071fmsmh4`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 47 unchanged existing pieces + 17 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/19 patches, 6 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 9773, 'max_short_mm': 66.2581, 'phantom_cells': 738, 'max_phantom_mm': 186.3146}; after {'missing': 4, 'short_cells': 589, 'max_short_mm': 23.1695, 'phantom_cells': 738, 'max_phantom_mm': 186.3146}.

- #1 at [76, 52]: 6469 cells, 1385.380 cm³ deficit, accepted, 2 hulls.
- #2 at [158, 182]: 7 cells, 0.928 cm³ deficit, no 3x3, 0 hulls.
- #3 at [163, 52]: 8 cells, 0.989 cm³ deficit, no 3x3, 0 hulls.
- #4 at [164, 84]: 83 cells, 9.084 cm³ deficit, remaining budget, 0 hulls.
- #5 at [169, 179]: 10 cells, 2.752 cm³ deficit, no 3x3, 0 hulls.
- #6 at [175, 48]: 27 cells, 6.879 cm³ deficit, remaining budget, 0 hulls.
- #7 at [176, 84]: 83 cells, 9.175 cm³ deficit, remaining budget, 0 hulls.
- #8 at [178, 183]: 1 cells, 0.180 cm³ deficit, no 3x3, 0 hulls.
- #9 at [179, 184]: 2 cells, 0.419 cm³ deficit, no 3x3, 0 hulls.
- #10 at [181, 47]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
- #11 at [184, 11]: 473 cells, 97.082 cm³ deficit, accepted, 1 hulls.
- #12 at [184, 216]: 178 cells, 62.154 cm³ deficit, accepted, 1 hulls.
- #13 at [192, 54]: 1483 cells, 191.287 cm³ deficit, accepted, 1 hulls.
- #14 at [192, 196]: 363 cells, 55.585 cm³ deficit, remaining budget, 0 hulls.
- #15 at [216, 24]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #16 at [218, 23]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #17 at [218, 71]: 581 cells, 101.699 cm³ deficit, accepted, 1 hulls.
- #18 at [219, 22]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #19 at [223, 220]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
back: 1/3 patches, 11 hulls; skipped 0 without a hit and 28 with d>80 mm. Before {'missing': 0, 'short_cells': 7890, 'max_short_mm': 160.6694, 'phantom_cells': 791, 'max_phantom_mm': 47.6861}; after {'missing': 0, 'short_cells': 37, 'max_short_mm': 160.6694, 'phantom_cells': 791, 'max_phantom_mm': 47.6861}.

- #1 at [19, 128]: 7853 cells, 2662.701 cm³ deficit, accepted, 11 hulls.
- #2 at [20, 123]: 8 cells, 4.098 cm³ deficit, no 3x3, 0 hulls.
- #3 at [211, 185]: 1 cells, 0.185 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 17 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
