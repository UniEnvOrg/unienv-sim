# ABO B084W2WJH2: brown stool with a flared back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.8797492 of 1.8798991 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b084w2sxw9`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/10 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3288, 'max_short_mm': 39.5629, 'phantom_cells': 14, 'max_phantom_mm': 36.8165}; after {'missing': 0, 'short_cells': 28, 'max_short_mm': 9.5666, 'phantom_cells': 15, 'max_phantom_mm': 36.8165}.

- #1 at [31, 4]: 890 cells, 135.967 cm³ deficit, accepted, 2 hulls.
- #2 at [31, 73]: 950 cells, 240.596 cm³ deficit, accepted, 2 hulls.
- #3 at [35, 46]: 339 cells, 45.278 cm³ deficit, accepted, 3 hulls.
- #4 at [36, 42]: 4 cells, 0.522 cm³ deficit, no 3x3, 0 hulls.
- #5 at [37, 29]: 6 cells, 0.780 cm³ deficit, no 3x3, 0 hulls.
- #6 at [37, 35]: 4 cells, 0.437 cm³ deficit, no 3x3, 0 hulls.
- #7 at [38, 18]: 8 cells, 1.329 cm³ deficit, no 3x3, 0 hulls.
- #8 at [91, 20]: 1081 cells, 195.692 cm³ deficit, accepted, 1 hulls.
- #9 at [110, 100]: 3 cells, 0.586 cm³ deficit, no 3x3, 0 hulls.
- #10 at [114, 5]: 3 cells, 0.341 cm³ deficit, no 3x3, 0 hulls.
back: 1/5 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 52, 'max_short_mm': 8.1023, 'phantom_cells': 961, 'max_phantom_mm': 11.0733}; after {'missing': 0, 'short_cells': 16, 'max_short_mm': 8.1023, 'phantom_cells': 961, 'max_phantom_mm': 11.0733}.

- #1 at [5, 217]: 2 cells, 0.252 cm³ deficit, no 3x3, 0 hulls.
- #2 at [9, 218]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #3 at [62, 207]: 5 cells, 0.542 cm³ deficit, no 3x3, 0 hulls.
- #4 at [87, 204]: 36 cells, 4.296 cm³ deficit, accepted, 1 hulls.
- #5 at [99, 211]: 8 cells, 1.264 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 57 convex hulls including 9 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
