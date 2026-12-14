# ABO B0714QGC72: amazon brand – stone & beam bradbury chesterfield tufted leather sofa couch, cognac

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded convex pieces. Connected components subdivided by 36 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 59 (budget 64). Lost through-rays and signed premature hits: 35 → 6. Baseline covered scan area 10.9892948 of 11.0456385 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,163,1,4,4,0,-0.09890243099999999,35,35,no_gain
fine1,164,1,4,4,0,0.0,35,34,keep
coarse1,27,span,39,38,2,0.4027596828999999,34,30,keep
fine1,165,1,5,49,0,0.09890243099999996,30,31,no_gain
fine1,166,1,5,49,0,0.19780486199999991,30,30,no_gain
fine1,167,1,5,49,0,0.2967072929999999,30,30,no_gain
coarse1,27,span,8,7,2,0.4027596828999999,30,28,keep
fine0,170,0,41,51,1,-0.23651053899999994,28,,degenerate
fine0,171,0,41,51,1,0.0,28,27,keep
coarse1,27,span,0,0,2,0.4027596828999999,27,25,keep
fine1,164,1,4,3,0,0.0,25,25,no_gain
fine0,108,1,19,16,1,0.0,25,25,no_gain
fine1,163,1,5,48,2,0.45595435799999984,25,23,keep
fine1,161,1,13,9,2,0.45595435799999984,23,21,keep
fine0,258,1,3,2,1,0.7095316169999998,21,19,keep
fine0,172,0,46,55,1,0.23651053899999988,19,20,no_gain
fine0,173,0,46,55,1,0.47302107799999976,19,20,no_gain
fine0,168,0,12,53,1,-0.7095316169999998,19,19,no_gain
fine0,169,0,12,53,1,-0.4730210779999999,19,19,no_gain
fine0,170,0,45,54,1,-0.23651053899999994,19,,degenerate
fine1,169,1,2,1,2,0.4749524562499999,19,18,keep
fine0,174,0,1,57,1,0.7095316169999998,18,18,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 8, "before": 18, "block": [9], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.057382156794446804, "k": 9, "miss": 0.0, "plane": 0.45595435799999984, "residual": 0.0, "u": 49}], "decision": "keep", "n": 57, "ray": ["fine1", 164, "1"], "size": 58}
{"after": 6, "before": 8, "block": [14], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.05518568001856332, "k": 14, "miss": 0.0, "plane": 0.4749524562499999, "residual": 0.002112188, "u": 53}], "decision": "keep", "n": 58, "ray": ["fine0", 168, "0"], "size": 59}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p6jvmzd`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 59 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/26 patches, 5 hulls; skipped 0 without a hit and 111 with d>80 mm. Before {'missing': 0, 'short_cells': 30491, 'max_short_mm': 199.1427, 'phantom_cells': 503, 'max_phantom_mm': 133.4828}; after {'missing': 0, 'short_cells': 10844, 'max_short_mm': 199.1427, 'phantom_cells': 503, 'max_phantom_mm': 133.4828}.

- #1 at [63, 357]: 2 cells, 1.673 cm³ deficit, no 3x3, 0 hulls.
- #2 at [66, 169]: 102 cells, 35.281 cm³ deficit, no 3x3, 0 hulls.
- #3 at [67, 90]: 158 cells, 31.224 cm³ deficit, remaining budget, 0 hulls.
- #4 at [67, 242]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #5 at [67, 245]: 10325 cells, 2347.029 cm³ deficit, remaining budget, 0 hulls.
- #6 at [68, 160]: 6 cells, 0.615 cm³ deficit, no 3x3, 0 hulls.
- #7 at [68, 230]: 5346 cells, 1023.035 cm³ deficit, accepted, 2 hulls.
- #8 at [69, 232]: 1 cells, 1.473 cm³ deficit, no 3x3, 0 hulls.
- #9 at [71, 72]: 12891 cells, 2404.510 cm³ deficit, accepted, 2 hulls.
- #10 at [72, 88]: 2 cells, 0.249 cm³ deficit, no 3x3, 0 hulls.
- #11 at [73, 85]: 3 cells, 0.470 cm³ deficit, no 3x3, 0 hulls.
- #12 at [74, 82]: 2 cells, 0.283 cm³ deficit, no 3x3, 0 hulls.
- #13 at [75, 76]: 7 cells, 0.858 cm³ deficit, no 3x3, 0 hulls.
- #14 at [82, 73]: 4 cells, 0.604 cm³ deficit, no 3x3, 0 hulls.
- #15 at [89, 398]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #16 at [108, 71]: 12 cells, 1.815 cm³ deficit, no 3x3, 0 hulls.
- #17 at [121, 70]: 5 cells, 0.733 cm³ deficit, no 3x3, 0 hulls.
- #18 at [148, 69]: 14 cells, 2.023 cm³ deficit, no 3x3, 0 hulls.
- #19 at [162, 68]: 2 cells, 0.488 cm³ deficit, no 3x3, 0 hulls.
- #20 at [163, 124]: 1422 cells, 232.853 cm³ deficit, accepted, 1 hulls.
- #21 at [175, 68]: 23 cells, 5.530 cm³ deficit, no 3x3, 0 hulls.
- #22 at [189, 401]: 1 cells, 0.298 cm³ deficit, no 3x3, 0 hulls.
- #23 at [191, 72]: 1 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #24 at [191, 241]: 1 cells, 0.555 cm³ deficit, no 3x3, 0 hulls.
- #25 at [194, 365]: 35 cells, 30.683 cm³ deficit, no 3x3, 0 hulls.
- #26 at [195, 91]: 13 cells, 1.396 cm³ deficit, no 3x3, 0 hulls.
back: 0/18 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1603, 'max_short_mm': 18.0176, 'phantom_cells': 3322, 'max_phantom_mm': 59.8726}; after {'missing': 0, 'short_cells': 1603, 'max_short_mm': 18.0176, 'phantom_cells': 3322, 'max_phantom_mm': 59.8726}.

- #1 at [75, 136]: 82 cells, 20.485 cm³ deficit, remaining budget, 0 hulls.
- #2 at [98, 127]: 307 cells, 67.879 cm³ deficit, remaining budget, 0 hulls.
- #3 at [137, 131]: 182 cells, 40.377 cm³ deficit, remaining budget, 0 hulls.
- #4 at [172, 130]: 213 cells, 42.851 cm³ deficit, remaining budget, 0 hulls.
- #5 at [205, 131]: 271 cells, 71.925 cm³ deficit, remaining budget, 0 hulls.
- #6 at [242, 132]: 205 cells, 43.309 cm³ deficit, remaining budget, 0 hulls.
- #7 at [270, 128]: 9 cells, 1.049 cm³ deficit, no 3x3, 0 hulls.
- #8 at [270, 131]: 12 cells, 1.465 cm³ deficit, no 3x3, 0 hulls.
- #9 at [283, 134]: 119 cells, 19.879 cm³ deficit, remaining budget, 0 hulls.
- #10 at [309, 127]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #11 at [317, 135]: 98 cells, 17.287 cm³ deficit, remaining budget, 0 hulls.
- #12 at [338, 127]: 16 cells, 1.806 cm³ deficit, no 3x3, 0 hulls.
- #13 at [347, 128]: 2 cells, 0.209 cm³ deficit, no 3x3, 0 hulls.
- #14 at [349, 136]: 54 cells, 10.889 cm³ deficit, remaining budget, 0 hulls.
- #15 at [378, 125]: 25 cells, 4.450 cm³ deficit, remaining budget, 0 hulls.
- #16 at [380, 139]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #17 at [381, 140]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #18 at [382, 141]: 5 cells, 0.647 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 5 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
