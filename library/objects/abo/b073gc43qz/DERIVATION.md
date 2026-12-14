# ABO B073GC43QZ: amazon brand – rivet martin modern storage bench, scopic blue

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB. Reversed triangle winding and normals on components [18, 19, 20, 21, 22, 23] to face outward.

35 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 24 → 35 (budget 64). Lost through-rays and signed premature hits: 21 → 4. Baseline covered scan area 3.5122290 of 3.5130700 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,40,span,3,3,1,-0.1721423725,21,21,no_gain
coarse0,41,span,3,3,1,-0.137713898,21,21,no_gain
coarse0,42,span,3,3,1,-0.1032854235,21,21,no_gain
coarse0,43,span,3,3,1,-0.068856949,21,21,no_gain
coarse0,44,span,3,3,1,-0.0344284745,21,21,no_gain
coarse0,45,span,3,3,1,0.0,21,21,no_gain
coarse0,46,span,3,3,1,0.0344284745,21,21,no_gain
coarse0,47,span,3,3,1,0.068856949,21,21,no_gain
coarse0,48,span,3,3,1,0.10328542349999997,21,21,no_gain
coarse0,49,span,3,3,1,0.137713898,21,21,no_gain
coarse0,50,span,3,3,1,0.17214237250000003,21,21,no_gain
coarse1,39,span,3,3,0,-0.4266979332,21,21,no_gain
coarse1,40,span,3,3,0,-0.35558161099999996,21,21,no_gain
coarse1,42,span,3,3,0,-0.2133489666,21,21,no_gain
coarse1,43,span,3,3,0,-0.1422326444,21,21,no_gain
coarse1,44,span,3,3,0,-0.07111632220000003,21,21,no_gain
coarse1,46,span,3,3,0,0.07111632220000003,21,21,no_gain
coarse1,47,span,3,3,0,0.1422326444,21,21,no_gain
coarse1,48,span,3,3,0,0.21334896659999997,21,21,no_gain
coarse1,50,span,3,3,0,0.355581611,21,21,no_gain
coarse1,51,span,3,3,0,0.4266979332,21,21,no_gain
coarse0,40,span,1,1,1,-0.1721423725,21,21,no_gain
coarse0,41,span,1,1,1,-0.137713898,21,21,no_gain
coarse0,42,span,1,1,1,-0.1032854235,21,21,no_gain
coarse0,43,span,1,1,1,-0.068856949,21,21,no_gain
coarse0,44,span,1,1,1,-0.0344284745,21,21,no_gain
coarse0,45,span,1,1,1,0.0,21,21,no_gain
coarse0,46,span,1,1,1,0.0344284745,21,21,no_gain
coarse0,47,span,1,1,1,0.068856949,21,21,no_gain
coarse0,48,span,1,1,1,0.10328542349999997,21,21,no_gain
coarse0,49,span,1,1,1,0.137713898,21,21,no_gain
coarse0,50,span,1,1,1,0.17214237250000003,21,21,no_gain
coarse1,39,span,1,1,0,-0.4266979332,21,21,no_gain
coarse1,40,span,1,1,0,-0.35558161099999996,21,21,no_gain
coarse1,42,span,1,1,0,-0.2133489666,21,21,no_gain
coarse1,43,span,1,1,0,-0.1422326444,21,21,no_gain
coarse1,44,span,1,1,0,-0.07111632220000003,21,21,no_gain
coarse1,46,span,1,1,0,0.07111632220000003,21,21,no_gain
coarse1,47,span,1,1,0,0.1422326444,21,21,no_gain
coarse1,48,span,1,1,0,0.21334896659999997,21,21,no_gain
coarse1,50,span,1,1,0,0.355581611,21,21,no_gain
coarse1,51,span,1,1,0,0.4266979332,21,21,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 15, "before": 21, "block": [1, 3], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.9810037554352116, "k": 1, "miss": 0.0, "plane": -0.1721423725, "residual": 0.0, "u": 1}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.9924173604592958, "k": 3, "miss": 0.0, "plane": -0.1721423725, "residual": 0.0, "u": 3}], "decision": "keep", "n": 24, "ray": ["coarse0", 40, "span"], "size": 26}
{"after": 14, "before": 15, "block": [5], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.9957645238853242, "k": 5, "miss": 0.0, "plane": 0.0344284745, "residual": 0.0, "u": 25}], "decision": "keep", "n": 26, "ray": ["coarse0", 46, "span"], "size": 27}
{"after": 11, "before": 14, "block": [2], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.9787578232119503, "k": 2, "miss": 0.0, "plane": 0.068856949, "residual": 0.0, "u": 27}], "decision": "keep", "n": 27, "ray": ["coarse0", 47, "span"], "size": 28}
{"after": 10, "before": 11, "block": [3, 7], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.978992483802091, "k": 3, "miss": 0.0, "plane": 0.3432234024, "residual": 0.0, "u": 31}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.9956368643307977, "k": 7, "miss": 0.0, "plane": 0.17214237250000003, "residual": 0.0, "u": 29}], "decision": "keep", "n": 28, "ray": ["coarse0", 50, "span"], "size": 30}
{"after": 5, "before": 10, "block": [6, 9], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.03972938817136701, "k": 6, "miss": 0.0, "plane": -0.4266979332, "residual": 0.0, "u": 24}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.03972929849582563, "k": 9, "miss": 0.0, "plane": -0.4266979332, "residual": 0.0, "u": 33}], "decision": "keep", "n": 30, "ray": ["coarse1", 39, "span"], "size": 32}
{"after": 6, "before": 5, "block": [1], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.02964852050728621, "k": 1, "miss": 0.0, "plane": 0.07111632220000003, "residual": 0.0, "u": 26}], "decision": "no_gain", "n": 32, "ray": ["coarse1", 46, "span"], "size": 33}
{"after": 7, "before": 5, "block": [1], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.02947325294464563, "k": 1, "miss": 0.0, "plane": 0.1422326444, "residual": 0.0, "u": 26}], "decision": "no_gain", "n": 32, "ray": ["coarse1", 47, "span"], "size": 33}
{"after": 7, "before": 5, "block": [1], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.029297985382004954, "k": 1, "miss": 0.0, "plane": 0.21334896659999997, "residual": 0.0, "u": 26}], "decision": "no_gain", "n": 32, "ray": ["coarse1", 48, "span"], "size": 33}
{"after": 4, "before": 5, "block": [1, 7, 11], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.02894745025672371, "k": 1, "miss": 0.0, "plane": 0.355581611, "residual": 0.0, "u": 26}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.025939549540930987, "k": 7, "miss": 0.0, "plane": 0.355581611, "residual": 0.0, "u": 39}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.025939608904876787, "k": 11, "miss": 0.0, "plane": 0.355581611, "residual": 0.0, "u": 37}], "decision": "keep", "n": 32, "ray": ["coarse1", 50, "span"], "size": 35}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b073g7bvbp`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 35 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/11 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 225, 'max_short_mm': 35.4225, 'phantom_cells': 3326, 'max_phantom_mm': 16.8131}; after {'missing': 0, 'short_cells': 225, 'max_short_mm': 35.4225, 'phantom_cells': 3326, 'max_phantom_mm': 16.8131}.

- #1 at [51, 2]: 15 cells, 9.020 cm³ deficit, no 3x3, 0 hulls.
- #2 at [119, 2]: 66 cells, 44.388 cm³ deficit, no 3x3, 0 hulls.
- #3 at [128, 94]: 90 cells, 40.914 cm³ deficit, no 3x3, 0 hulls.
- #4 at [185, 3]: 11 cells, 2.553 cm³ deficit, no 3x3, 0 hulls.
- #5 at [198, 4]: 1 cells, 0.240 cm³ deficit, no 3x3, 0 hulls.
- #6 at [198, 93]: 1 cells, 0.185 cm³ deficit, no 3x3, 0 hulls.
- #7 at [199, 6]: 2 cells, 0.424 cm³ deficit, no 3x3, 0 hulls.
- #8 at [199, 92]: 1 cells, 0.369 cm³ deficit, no 3x3, 0 hulls.
- #9 at [199, 94]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #10 at [200, 15]: 2 cells, 1.311 cm³ deficit, no 3x3, 0 hulls.
- #11 at [200, 48]: 35 cells, 19.783 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 35 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Seat-only check: unobstructed from above, 50/50 mutual hits on the centre and 7×7 fixed top-down grid, no backrest. Storage is shown closed.
