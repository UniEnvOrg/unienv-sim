# ABO B07GZW9PKJ: black tufted bench with a slatted lower shelf

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 23 → 23 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 3.2497288 of 3.2497306 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07gzmsrnf`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 23 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/14 patches, 4 hulls; skipped 75 without a hit and 0 with d>80 mm. Before {'missing': 75, 'short_cells': 558, 'max_short_mm': 68.2366, 'phantom_cells': 4913, 'max_phantom_mm': 28.7914}; after {'missing': 75, 'short_cells': 256, 'max_short_mm': 68.2366, 'phantom_cells': 4913, 'max_phantom_mm': 28.7914}.

- #1 at [55, 83]: 17 cells, 1.775 cm³ deficit, no 3x3, 0 hulls.
- #2 at [56, 0]: 96 cells, 39.535 cm³ deficit, no 3x3, 0 hulls.
- #3 at [77, 84]: 5 cells, 0.502 cm³ deficit, no 3x3, 0 hulls.
- #4 at [83, 84]: 44 cells, 4.905 cm³ deficit, no 3x3, 0 hulls.
- #5 at [113, 83]: 83 cells, 11.505 cm³ deficit, accepted, 1 hulls.
- #6 at [129, 79]: 32 cells, 3.504 cm³ deficit, accepted, 1 hulls.
- #7 at [148, 85]: 1 cells, 0.161 cm³ deficit, no 3x3, 0 hulls.
- #8 at [149, 83]: 98 cells, 22.811 cm³ deficit, accepted, 1 hulls.
- #9 at [153, 78]: 89 cells, 9.852 cm³ deficit, accepted, 1 hulls.
- #10 at [181, 2]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #11 at [195, 1]: 6 cells, 0.621 cm³ deficit, no 3x3, 0 hulls.
- #12 at [213, 67]: 13 cells, 1.359 cm³ deficit, no 3x3, 0 hulls.
- #13 at [215, 52]: 4 cells, 0.403 cm³ deficit, no 3x3, 0 hulls.
- #14 at [218, 2]: 68 cells, 25.068 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 27 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy ottoman remapped to bench: long padded seat with a slatted lower shelf. Seat-only grid, accessible top 81/81.
