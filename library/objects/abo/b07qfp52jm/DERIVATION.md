# ABO B07QFP52JM: amazon brand – rivet damien mid-century modern channel-backed living room chair, leather, cognac

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

11 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 11 → 11 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 6.7834900 of 6.7834900 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qbmqck7`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 11 unchanged existing pieces + 17 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/20 patches, 10 hulls; skipped 7 without a hit and 1 with d>80 mm. Before {'missing': 7, 'short_cells': 8286, 'max_short_mm': 125.3789, 'phantom_cells': 15, 'max_phantom_mm': 6.0037}; after {'missing': 7, 'short_cells': 126, 'max_short_mm': 125.3789, 'phantom_cells': 15, 'max_phantom_mm': 6.0037}.

- #1 at [63, 134]: 1 cells, 0.775 cm³ deficit, no 3x3, 0 hulls.
- #2 at [64, 126]: 70 cells, 46.686 cm³ deficit, accepted, 4 hulls.
- #3 at [65, 32]: 76 cells, 31.466 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [67, 80]: 4 cells, 1.317 cm³ deficit, no 3x3, 0 hulls.
- #5 at [67, 107]: 3 cells, 1.597 cm³ deficit, no 3x3, 0 hulls.
- #6 at [68, 30]: 5 cells, 1.436 cm³ deficit, no 3x3, 0 hulls.
- #7 at [68, 77]: 3 cells, 0.629 cm³ deficit, no 3x3, 0 hulls.
- #8 at [68, 84]: 2 cells, 0.339 cm³ deficit, no 3x3, 0 hulls.
- #9 at [68, 104]: 2 cells, 0.419 cm³ deficit, no 3x3, 0 hulls.
- #10 at [68, 111]: 3 cells, 0.695 cm³ deficit, no 3x3, 0 hulls.
- #11 at [69, 89]: 13 cells, 2.263 cm³ deficit, no 3x3, 0 hulls.
- #12 at [69, 160]: 3 cells, 0.533 cm³ deficit, no 3x3, 0 hulls.
- #13 at [73, 111]: 248 cells, 29.578 cm³ deficit, accepted, 1 hulls.
- #14 at [76, 49]: 103 cells, 11.065 cm³ deficit, accepted, 1 hulls.
- #15 at [86, 136]: 1424 cells, 187.629 cm³ deficit, accepted, 1 hulls.
- #16 at [92, 37]: 46 cells, 4.826 cm³ deficit, accepted, 1 hulls.
- #17 at [93, 30]: 6103 cells, 927.182 cm³ deficit, accepted, 1 hulls.
- #18 at [121, 33]: 166 cells, 17.141 cm³ deficit, accepted, 1 hulls.
- #19 at [187, 161]: 8 cells, 2.886 cm³ deficit, no 3x3, 0 hulls.
- #20 at [192, 28]: 2 cells, 1.746 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4531, 'max_short_mm': 34.6197, 'phantom_cells': 10, 'max_phantom_mm': 9.5157}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9469, 'phantom_cells': 10, 'max_phantom_mm': 9.5157}.

- #1 at [29, 109]: 4531 cells, 2032.412 cm³ deficit, accepted, 7 hulls.


## Release checks

Final proxy: 28 convex hulls including 17 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy ottoman label corrected: the scan and listing show a armchair. No change to scan size.
