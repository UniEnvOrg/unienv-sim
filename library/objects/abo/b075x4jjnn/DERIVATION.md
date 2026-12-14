# ABO B075X4JJNN: amazon brand – stone & beam st. cloud modern armless straight back settee, bear

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 29 → 29. Baseline covered scan area 7.9843126 of 7.9843126 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 719.19 cm² (6.762%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 5, "before": 4512, "decision": "add", "index": 48, "source_area_m2": 0.22878796987373362, "source_faces": 150, "view": "+z"}
{"after": 3, "before": 5, "decision": "add", "index": 49, "source_area_m2": 0.003337794188767189, "source_faces": 2, "view": "+z"}
{"after": 2, "before": 3, "decision": "add", "index": 50, "source_area_m2": 0.0002738793585534849, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 2, "decision": "add", "index": 51, "source_area_m2": 0.0002041712027282625, "source_faces": 1, "view": "+z"}
```

Separate variant of `objects/abo/b075x4qfk2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 52 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/20 patches, 5 hulls; skipped 1 without a hit and 7 with d>80 mm. Before {'missing': 1, 'short_cells': 779, 'max_short_mm': 180.5144, 'phantom_cells': 1551, 'max_phantom_mm': 59.4919}; after {'missing': 1, 'short_cells': 122, 'max_short_mm': 180.5144, 'phantom_cells': 1551, 'max_phantom_mm': 59.4919}.

- #1 at [61, 21]: 8 cells, 6.373 cm³ deficit, no 3x3, 0 hulls.
- #2 at [63, 22]: 42 cells, 5.365 cm³ deficit, accepted, 1 hulls.
- #3 at [67, 215]: 1 cells, 0.158 cm³ deficit, no 3x3, 0 hulls.
- #4 at [68, 38]: 1 cells, 0.148 cm³ deficit, no 3x3, 0 hulls.
- #5 at [68, 208]: 2 cells, 0.317 cm³ deficit, no 3x3, 0 hulls.
- #6 at [73, 226]: 4 cells, 0.406 cm³ deficit, no 3x3, 0 hulls.
- #7 at [78, 225]: 3 cells, 0.365 cm³ deficit, no 3x3, 0 hulls.
- #8 at [88, 223]: 115 cells, 23.813 cm³ deficit, accepted, 1 hulls.
- #9 at [90, 21]: 369 cells, 61.133 cm³ deficit, accepted, 1 hulls.
- #10 at [157, 3]: 16 cells, 2.779 cm³ deficit, no 3x3, 0 hulls.
- #11 at [158, 229]: 6 cells, 0.890 cm³ deficit, no 3x3, 0 hulls.
- #12 at [159, 18]: 7 cells, 1.099 cm³ deficit, no 3x3, 0 hulls.
- #13 at [163, 6]: 49 cells, 10.518 cm³ deficit, accepted, 1 hulls.
- #14 at [163, 244]: 3 cells, 0.336 cm³ deficit, no 3x3, 0 hulls.
- #15 at [165, 230]: 5 cells, 0.617 cm³ deficit, no 3x3, 0 hulls.
- #16 at [166, 233]: 21 cells, 4.027 cm³ deficit, remaining budget, 0 hulls.
- #17 at [168, 96]: 8 cells, 0.809 cm³ deficit, no 3x3, 0 hulls.
- #18 at [168, 131]: 4 cells, 0.402 cm³ deficit, no 3x3, 0 hulls.
- #19 at [168, 136]: 26 cells, 2.684 cm³ deficit, no 3x3, 0 hulls.
- #20 at [168, 186]: 82 cells, 10.120 cm³ deficit, accepted, 1 hulls.
back: 1/2 patches, 7 hulls; skipped 64 without a hit and 0 with d>80 mm. Before {'missing': 64, 'short_cells': 12797, 'max_short_mm': 67.8276, 'phantom_cells': 160, 'max_phantom_mm': 42.1416}; after {'missing': 64, 'short_cells': 4, 'max_short_mm': 6.6632, 'phantom_cells': 160, 'max_phantom_mm': 42.1416}.

- #1 at [21, 106]: 12793 cells, 4771.715 cm³ deficit, accepted, 7 hulls.
- #2 at [221, 198]: 4 cells, 0.551 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 12 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
