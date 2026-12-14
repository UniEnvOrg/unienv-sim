# ABO B076HDDMKM: dark brown padded dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces. Connected components subdivided by 17 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 23 → 23 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.2129968 of 1.2129968 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075zzyh4b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 23 unchanged existing pieces + 2 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/8 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 126, 'max_short_mm': 33.2877, 'phantom_cells': 3, 'max_phantom_mm': 13.0437}; after {'missing': 0, 'short_cells': 126, 'max_short_mm': 33.2877, 'phantom_cells': 3, 'max_phantom_mm': 13.0437}.

- #1 at [30, 56]: 12 cells, 7.600 cm³ deficit, no 3x3, 0 hulls.
- #2 at [31, 16]: 11 cells, 2.059 cm³ deficit, no 3x3, 0 hulls.
- #3 at [32, 4]: 1 cells, 0.152 cm³ deficit, no 3x3, 0 hulls.
- #4 at [32, 7]: 4 cells, 0.591 cm³ deficit, no 3x3, 0 hulls.
- #5 at [32, 70]: 4 cells, 0.605 cm³ deficit, no 3x3, 0 hulls.
- #6 at [32, 75]: 1 cells, 0.150 cm³ deficit, no 3x3, 0 hulls.
- #7 at [57, 76]: 27 cells, 2.860 cm³ deficit, no 3x3, 0 hulls.
- #8 at [110, 12]: 66 cells, 21.969 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 2 hulls; skipped 9 without a hit and 0 with d>80 mm. Before {'missing': 9, 'short_cells': 186, 'max_short_mm': 18.4023, 'phantom_cells': 1527, 'max_phantom_mm': 7.1532}; after {'missing': 9, 'short_cells': 4, 'max_short_mm': 7.4827, 'phantom_cells': 1527, 'max_phantom_mm': 7.1532}.

- #1 at [4, 173]: 106 cells, 15.231 cm³ deficit, accepted, 1 hulls.
- #2 at [55, 178]: 4 cells, 0.601 cm³ deficit, no 3x3, 0 hulls.
- #3 at [60, 170]: 76 cells, 14.096 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 25 convex hulls including 2 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

G13 up advisory inconclusive; standing drop settles with four contacts, tilt 0.086 degrees.
