# ABO B07TF7XYXM: light grey stitched shell chair on black legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 16 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.3828593 of 1.3844166 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qr6tb92`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/13 patches, 1 hulls; skipped 23 without a hit and 1 with d>80 mm. Before {'missing': 23, 'short_cells': 161, 'max_short_mm': 393.565, 'phantom_cells': 2902, 'max_phantom_mm': 45.9699}; after {'missing': 23, 'short_cells': 61, 'max_short_mm': 393.565, 'phantom_cells': 2902, 'max_phantom_mm': 45.9699}.

- #1 at [82, 86]: 2 cells, 0.221 cm³ deficit, no 3x3, 0 hulls.
- #2 at [83, 10]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #3 at [85, 85]: 2 cells, 0.261 cm³ deficit, no 3x3, 0 hulls.
- #4 at [87, 11]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #5 at [87, 84]: 3 cells, 0.413 cm³ deficit, no 3x3, 0 hulls.
- #6 at [90, 12]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #7 at [90, 83]: 2 cells, 0.307 cm³ deficit, no 3x3, 0 hulls.
- #8 at [92, 13]: 42 cells, 8.726 cm³ deficit, no 3x3, 0 hulls.
- #9 at [93, 82]: 1 cells, 0.178 cm³ deficit, no 3x3, 0 hulls.
- #10 at [95, 81]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
- #11 at [97, 50]: 100 cells, 16.457 cm³ deficit, accepted, 1 hulls.
- #12 at [106, 35]: 3 cells, 0.398 cm³ deficit, no 3x3, 0 hulls.
- #13 at [109, 51]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
back: 3/11 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 476, 'max_short_mm': 11.7901, 'phantom_cells': 726, 'max_phantom_mm': 10.6712}; after {'missing': 0, 'short_cells': 46, 'max_short_mm': 11.7901, 'phantom_cells': 726, 'max_phantom_mm': 10.6712}.

- #1 at [10, 131]: 8 cells, 1.152 cm³ deficit, no 3x3, 0 hulls.
- #2 at [15, 140]: 346 cells, 51.397 cm³ deficit, accepted, 1 hulls.
- #3 at [15, 156]: 1 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #4 at [16, 158]: 2 cells, 0.468 cm³ deficit, no 3x3, 0 hulls.
- #5 at [17, 160]: 2 cells, 0.364 cm³ deficit, no 3x3, 0 hulls.
- #6 at [18, 163]: 1 cells, 0.164 cm³ deficit, no 3x3, 0 hulls.
- #7 at [41, 143]: 16 cells, 1.952 cm³ deficit, no 3x3, 0 hulls.
- #8 at [70, 145]: 48 cells, 5.164 cm³ deficit, accepted, 1 hulls.
- #9 at [70, 160]: 36 cells, 4.216 cm³ deficit, accepted, 1 hulls.
- #10 at [80, 147]: 15 cells, 1.927 cm³ deficit, no 3x3, 0 hulls.
- #11 at [84, 144]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 52 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
