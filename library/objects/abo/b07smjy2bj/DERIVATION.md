# ABO B07SMJY2BJ: warm brown wooden corner bench with a slatted back

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 8.4923049 of 8.9842177 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -x late 1086.19 cm² (15.921%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 6334, "before": 6744, "decision": "add", "index": 48, "source_area_m2": 0.010307849701545638, "source_faces": 14, "view": "-x"}
{"after": 5958, "before": 6334, "decision": "add", "index": 49, "source_area_m2": 0.008819970156720243, "source_faces": 17, "view": "-x"}
{"after": 5749, "before": 5958, "decision": "split", "index": 50, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 5534, "before": 5958, "decision": "add", "index": 50, "source_area_m2": 0.006200764220012077, "source_faces": 4, "view": "-x"}
{"after": 5325, "before": 5534, "decision": "split", "index": 51, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 5110, "before": 5534, "decision": "add", "index": 51, "source_area_m2": 0.006200744129498774, "source_faces": 4, "view": "-x"}
{"after": 4901, "before": 5110, "decision": "split", "index": 52, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 4686, "before": 5110, "decision": "add", "index": 52, "source_area_m2": 0.006200732826896656, "source_faces": 4, "view": "-x"}
{"after": 4477, "before": 4686, "decision": "split", "index": 53, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 4315, "before": 4686, "decision": "add", "index": 53, "source_area_m2": 0.006030445722442803, "source_faces": 2, "view": "-x"}
{"after": 4106, "before": 4315, "decision": "split", "index": 54, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 3944, "before": 4315, "decision": "add", "index": 54, "source_area_m2": 0.006030440993666053, "source_faces": 2, "view": "-x"}
{"after": 3735, "before": 3944, "decision": "split", "index": 55, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 3573, "before": 3944, "decision": "add", "index": 55, "source_area_m2": 0.006030439976794054, "source_faces": 2, "view": "-x"}
{"after": 3364, "before": 3573, "decision": "split", "index": 56, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 3202, "before": 3573, "decision": "add", "index": 56, "source_area_m2": 0.006030434605437739, "source_faces": 2, "view": "-x"}
{"after": 2993, "before": 3202, "decision": "split", "index": 57, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 2831, "before": 3202, "decision": "add", "index": 57, "source_area_m2": 0.006030433784216888, "source_faces": 2, "view": "-x"}
{"after": 2622, "before": 2831, "decision": "split", "index": 58, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 2460, "before": 2831, "decision": "add", "index": 58, "source_area_m2": 0.006030422130339174, "source_faces": 2, "view": "-x"}
{"after": 2251, "before": 2460, "decision": "split", "index": 59, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 2089, "before": 2460, "decision": "add", "index": 59, "source_area_m2": 0.006030407497399378, "source_faces": 2, "view": "-x"}
{"after": 1880, "before": 2089, "decision": "split", "index": 60, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 1718, "before": 2089, "decision": "add", "index": 60, "source_area_m2": 0.006030403743695411, "source_faces": 2, "view": "-x"}
{"after": 1509, "before": 1718, "decision": "split", "index": 61, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 1382, "before": 1718, "decision": "add", "index": 61, "source_area_m2": 0.005986270532920697, "source_faces": 14, "view": "-x"}
{"after": 1173, "before": 1382, "decision": "split", "index": 62, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 1155, "before": 1382, "decision": "split", "index": 62, "plane": [2, 0.6940212849999999], "source_area_m2": 0.005409810398243607, "source_faces": 4, "view": "-x"}
{"after": 1058, "before": 1382, "decision": "add", "index": 62, "source_area_m2": 0.005398370540394817, "source_faces": 2, "view": "-x"}
{"after": 849, "before": 1058, "decision": "split", "index": 63, "plane": [2, 0.6944789899999999], "source_area_m2": 0.00661878057931666, "source_faces": 6, "view": "-x"}
{"after": 831, "before": 1058, "decision": "split", "index": 63, "plane": [2, 0.6940212849999999], "source_area_m2": 0.005409810398243607, "source_faces": 4, "view": "-x"}
{"after": 858, "before": 1058, "decision": "add", "index": 63, "source_area_m2": 0.00357481110817156, "source_faces": 15, "view": "-x"}
```

Hayes corner bench family representative. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed grid had 0/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/2 patches, 0 hulls; skipped 51 without a hit and 0 with d>80 mm. Before {'missing': 51, 'short_cells': 55, 'max_short_mm': 5.9942, 'phantom_cells': 57, 'max_phantom_mm': 113.3366}; after {'missing': 51, 'short_cells': 55, 'max_short_mm': 5.9942, 'phantom_cells': 57, 'max_phantom_mm': 113.3366}.

- #1 at [80, 280]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #2 at [106, 285]: 54 cells, 8.092 cm³ deficit, no 3x3, 0 hulls.
back: 0/15 patches, 0 hulls; skipped 133 without a hit and 0 with d>80 mm. Before {'missing': 133, 'short_cells': 2472, 'max_short_mm': 21.2523, 'phantom_cells': 1250, 'max_phantom_mm': 167.0872}; after {'missing': 133, 'short_cells': 2472, 'max_short_mm': 21.2523, 'phantom_cells': 1250, 'max_phantom_mm': 167.0872}.

- #1 at [17, 118]: 168 cells, 88.615 cm³ deficit, remaining budget, 0 hulls.
- #2 at [35, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #3 at [52, 118]: 168 cells, 88.666 cm³ deficit, remaining budget, 0 hulls.
- #4 at [69, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #5 at [124, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #6 at [141, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #7 at [158, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #8 at [210, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #9 at [227, 118]: 168 cells, 88.707 cm³ deficit, remaining budget, 0 hulls.
- #10 at [244, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #11 at [257, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #12 at [300, 118]: 139 cells, 52.714 cm³ deficit, remaining budget, 0 hulls.
- #13 at [315, 118]: 140 cells, 50.018 cm³ deficit, remaining budget, 0 hulls.
- #14 at [331, 118]: 156 cells, 36.186 cm³ deficit, remaining budget, 0 hulls.
- #15 at [339, 118]: 189 cells, 46.360 cm³ deficit, remaining budget, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The long back is on the -X side, facing +X. On the L-shaped seat the anchored grid checks the return and the swept contact probe checks the other leg.
