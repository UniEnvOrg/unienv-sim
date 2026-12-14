# ABO B075X52BH4: warm grey sofa with a tufted back and tapered legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 98 → 0. Baseline covered scan area 13.0507352 of 13.0615590 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,168,1,18,18,1,-0.6742255589999998,98,98,no_gain
fine0,169,1,18,18,1,-0.4494837059999999,98,98,no_gain
fine0,170,1,18,18,1,-0.22474185299999996,98,98,no_gain
fine0,171,1,18,18,1,0.0,98,98,no_gain
fine0,172,1,18,18,1,0.2247418529999999,98,98,no_gain
fine0,173,1,18,18,1,0.4494837059999998,98,98,no_gain
fine0,174,1,18,18,1,0.6742255589999998,98,98,no_gain
fine0,231,1,24,24,1,-0.6742255589999998,98,96,keep
fine0,243,1,25,49,1,0.4494837059999998,96,92,keep
fine0,258,1,26,51,1,0.6742255589999998,92,91,keep
depth+z,7672,early,27,48,0,-0.12960727141304346,11224,9563,keep
depth+z,95073,early,31,53,0,-0.12561935536956514,5666,4195,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 50, "before": 91, "block": [18], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.4203220517943204, "k": 18, "miss": 0.0, "plane": -0.6742255589999998, "residual": 0.0, "u": 18}], "decision": "keep", "n": 51, "ray": ["fine0", 168, "1"], "size": 52}
{"after": 13, "before": 50, "block": [19], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.05792258318506571, "k": 19, "miss": 0.0, "plane": 0.2247418529999999, "residual": 0.0, "u": 55}], "decision": "keep", "n": 52, "ray": ["fine0", 172, "1"], "size": 53}
{"after": 0, "before": 13, "block": [20], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.061147530863943755, "k": 20, "miss": 0.0, "plane": 0.6742255589999998, "residual": 0.0, "u": 57}], "decision": "keep", "n": 53, "ray": ["fine0", 174, "1"], "size": 54}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 556.61 cm² (2.764%), +z early 555.30 cm² (2.758%), +x early 501.43 cm² (3.298%), +x early 482.57 cm² (3.174%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b07p5lm5d3`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 56 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/39 patches, 8 hulls; skipped 0 without a hit and 92 with d>80 mm. Before {'missing': 0, 'short_cells': 6437, 'max_short_mm': 173.7961, 'phantom_cells': 1858, 'max_phantom_mm': 297.7449}; after {'missing': 0, 'short_cells': 909, 'max_short_mm': 173.7961, 'phantom_cells': 1858, 'max_phantom_mm': 297.7449}.

- #1 at [46, 148]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #2 at [46, 233]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #3 at [46, 252]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #4 at [46, 301]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #5 at [46, 323]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #6 at [46, 337]: 2 cells, 0.287 cm³ deficit, no 3x3, 0 hulls.
- #7 at [46, 359]: 4 cells, 0.574 cm³ deficit, no 3x3, 0 hulls.
- #8 at [50, 71]: 153 cells, 78.649 cm³ deficit, remaining budget, 0 hulls.
- #9 at [50, 165]: 401 cells, 174.498 cm³ deficit, remaining budget, 0 hulls.
- #10 at [50, 292]: 121 cells, 58.009 cm³ deficit, remaining budget, 0 hulls.
- #11 at [50, 350]: 53 cells, 41.491 cm³ deficit, no 3x3, 0 hulls.
- #12 at [52, 60]: 3 cells, 1.027 cm³ deficit, no 3x3, 0 hulls.
- #13 at [52, 163]: 1 cells, 0.483 cm³ deficit, no 3x3, 0 hulls.
- #14 at [52, 284]: 1 cells, 0.643 cm³ deficit, no 3x3, 0 hulls.
- #15 at [52, 290]: 3 cells, 2.128 cm³ deficit, no 3x3, 0 hulls.
- #16 at [53, 159]: 10 cells, 9.320 cm³ deficit, remaining budget, 0 hulls.
- #17 at [53, 286]: 12 cells, 12.673 cm³ deficit, remaining budget, 0 hulls.
- #18 at [55, 155]: 1 cells, 0.266 cm³ deficit, no 3x3, 0 hulls.
- #19 at [57, 291]: 1 cells, 0.222 cm³ deficit, no 3x3, 0 hulls.
- #20 at [59, 163]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #21 at [60, 158]: 675 cells, 307.998 cm³ deficit, accepted, 2 hulls.
- #22 at [60, 285]: 441 cells, 303.302 cm³ deficit, accepted, 2 hulls.
- #23 at [62, 212]: 1841 cells, 219.253 cm³ deficit, accepted, 1 hulls.
- #24 at [65, 336]: 707 cells, 82.642 cm³ deficit, accepted, 1 hulls.
- #25 at [66, 156]: 9 cells, 0.926 cm³ deficit, no 3x3, 0 hulls.
- #26 at [89, 176]: 1515 cells, 179.755 cm³ deficit, accepted, 1 hulls.
- #27 at [105, 36]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #28 at [119, 158]: 6 cells, 0.615 cm³ deficit, no 3x3, 0 hulls.
- #29 at [161, 446]: 6 cells, 1.412 cm³ deficit, no 3x3, 0 hulls.
- #30 at [174, 158]: 1 cells, 0.392 cm³ deficit, no 3x3, 0 hulls.
- #31 at [175, 3]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #32 at [175, 189]: 310 cells, 50.269 cm³ deficit, accepted, 1 hulls.
- #33 at [176, 290]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #34 at [177, 20]: 24 cells, 2.804 cm³ deficit, no 3x3, 0 hulls.
- #35 at [177, 163]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #36 at [177, 444]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #37 at [178, 407]: 15 cells, 1.576 cm³ deficit, no 3x3, 0 hulls.
- #38 at [180, 28]: 9 cells, 1.992 cm³ deficit, no 3x3, 0 hulls.
- #39 at [180, 308]: 9 cells, 1.203 cm³ deficit, no 3x3, 0 hulls.
back: 0/24 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 825, 'max_short_mm': 15.4036, 'phantom_cells': 9219, 'max_phantom_mm': 269.6373}; after {'missing': 0, 'short_cells': 825, 'max_short_mm': 15.4036, 'phantom_cells': 9219, 'max_phantom_mm': 269.6373}.

- #1 at [100, 110]: 7 cells, 0.771 cm³ deficit, no 3x3, 0 hulls.
- #2 at [100, 149]: 164 cells, 35.442 cm³ deficit, remaining budget, 0 hulls.
- #3 at [136, 110]: 6 cells, 0.659 cm³ deficit, no 3x3, 0 hulls.
- #4 at [140, 150]: 95 cells, 18.549 cm³ deficit, remaining budget, 0 hulls.
- #5 at [142, 156]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #6 at [172, 110]: 9 cells, 0.991 cm³ deficit, no 3x3, 0 hulls.
- #7 at [172, 155]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #8 at [177, 151]: 78 cells, 13.154 cm³ deficit, remaining budget, 0 hulls.
- #9 at [208, 110]: 8 cells, 0.886 cm³ deficit, no 3x3, 0 hulls.
- #10 at [208, 155]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #11 at [213, 152]: 53 cells, 9.021 cm³ deficit, remaining budget, 0 hulls.
- #12 at [226, 147]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #13 at [241, 110]: 9 cells, 0.988 cm³ deficit, no 3x3, 0 hulls.
- #14 at [251, 154]: 12 cells, 1.506 cm³ deficit, no 3x3, 0 hulls.
- #15 at [256, 144]: 11 cells, 1.230 cm³ deficit, remaining budget, 0 hulls.
- #16 at [274, 110]: 12 cells, 1.370 cm³ deficit, remaining budget, 0 hulls.
- #17 at [289, 142]: 47 cells, 5.861 cm³ deficit, remaining budget, 0 hulls.
- #18 at [292, 154]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #19 at [310, 110]: 22 cells, 2.541 cm³ deficit, remaining budget, 0 hulls.
- #20 at [321, 155]: 11 cells, 1.281 cm³ deficit, no 3x3, 0 hulls.
- #21 at [323, 139]: 110 cells, 14.980 cm³ deficit, remaining budget, 0 hulls.
- #22 at [334, 157]: 6 cells, 0.636 cm³ deficit, no 3x3, 0 hulls.
- #23 at [346, 110]: 23 cells, 2.712 cm³ deficit, remaining budget, 0 hulls.
- #24 at [358, 124]: 136 cells, 20.119 cm³ deficit, remaining budget, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 8 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy department label “home furniture and decor” narrowed to sofa by visual review: broad cushion span and raised back.
