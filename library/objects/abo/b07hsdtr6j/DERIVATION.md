# ABO B07HSDTR6J: amazon brand – rivet decatur modern faux leather kitchen counter-height stool, dark brown

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 44 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 1.4023619 of 1.4023619 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hsjy1jm`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 5 hulls; skipped 9 without a hit and 0 with d>80 mm. Before {'missing': 9, 'short_cells': 1100, 'max_short_mm': 57.7262, 'phantom_cells': 255, 'max_phantom_mm': 6.4731}; after {'missing': 9, 'short_cells': 14, 'max_short_mm': 12.6976, 'phantom_cells': 273, 'max_phantom_mm': 6.4731}.

- #1 at [29, 37]: 102 cells, 11.499 cm³ deficit, accepted, 1 hulls.
- #2 at [43, 80]: 8 cells, 0.869 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 73]: 102 cells, 12.562 cm³ deficit, accepted, 1 hulls.
- #4 at [77, 44]: 666 cells, 97.529 cm³ deficit, accepted, 1 hulls.
- #5 at [95, 9]: 120 cells, 14.781 cm³ deficit, accepted, 1 hulls.
- #6 at [106, 36]: 96 cells, 40.347 cm³ deficit, accepted, 1 hulls.
- #7 at [108, 5]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
- #8 at [109, 14]: 4 cells, 1.026 cm³ deficit, no 3x3, 0 hulls.
- #9 at [110, 29]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
back: 5/7 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2403, 'max_short_mm': 14.0732, 'phantom_cells': 0, 'max_phantom_mm': 3.2614}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 12.025, 'phantom_cells': 43, 'max_phantom_mm': 6.3955}.

- #1 at [2, 158]: 1 cells, 0.113 cm³ deficit, no 3x3, 0 hulls.
- #2 at [3, 138]: 2091 cells, 381.860 cm³ deficit, accepted, 1 hulls.
- #3 at [3, 174]: 10 cells, 2.285 cm³ deficit, no 3x3, 0 hulls.
- #4 at [55, 147]: 24 cells, 2.483 cm³ deficit, accepted, 1 hulls.
- #5 at [74, 155]: 175 cells, 29.222 cm³ deficit, accepted, 1 hulls.
- #6 at [81, 140]: 56 cells, 6.279 cm³ deficit, accepted, 1 hulls.
- #7 at [82, 173]: 46 cells, 6.010 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 58 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
