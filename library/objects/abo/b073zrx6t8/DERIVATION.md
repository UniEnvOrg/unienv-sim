# ABO B073ZRX6T8: amazon brand – stone & beam kristin round arm storage ottoman, sand

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

12 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 6 → 12 (budget 64). Lost through-rays and signed premature hits: 17 → 0. Baseline covered scan area 4.5988853 of 4.5988853 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,3,span,1,1,1,-0.1296112272,17,15,keep
coarse0,5,span,2,7,1,-0.04320374240000002,15,13,keep
coarse0,7,span,3,9,1,0.04320374239999997,13,11,keep
coarse0,9,span,4,11,1,0.1296112272,11,10,keep
coarse1,1,span,5,13,0,-0.3838109799999999,10,10,no_gain
coarse1,2,span,5,13,0,-0.3070487839999999,10,10,no_gain
coarse1,3,span,5,13,0,-0.23028658799999996,10,10,no_gain
coarse1,4,span,5,13,0,-0.15352439199999995,10,10,no_gain
coarse1,5,span,5,13,0,-0.07676219599999995,10,10,no_gain
coarse1,6,span,5,13,0,0.0,10,10,no_gain
coarse1,7,span,5,13,0,0.076762196,10,10,no_gain
coarse1,8,span,5,13,0,0.153524392,10,10,no_gain
coarse1,9,span,5,13,0,0.23028658800000001,10,10,no_gain
coarse1,10,span,5,13,0,0.307048784,10,10,no_gain
coarse1,1,span,1,6,0,-0.3838109799999999,10,10,no_gain
coarse1,2,span,1,6,0,-0.3070487839999999,10,10,no_gain
coarse1,3,span,1,6,0,-0.23028658799999996,10,10,no_gain
coarse1,4,span,1,6,0,-0.15352439199999995,10,10,no_gain
coarse1,5,span,1,6,0,-0.07676219599999995,10,10,no_gain
coarse1,6,span,1,6,0,0.0,10,10,no_gain
coarse1,7,span,1,6,0,0.076762196,10,10,no_gain
coarse1,8,span,1,6,0,0.153524392,10,10,no_gain
coarse1,9,span,1,6,0,0.23028658800000001,10,10,no_gain
coarse1,10,span,1,6,0,0.307048784,10,10,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 0, "before": 10, "block": [1, 5], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": false, "initial": 0.14401124825000267, "k": 1, "miss": 0.0, "plane": -0.3838109799999999, "residual": 0.0, "u": 6}, {"axis": 0, "direction": "long", "hit": false, "initial": 0.14617735899557927, "k": 5, "miss": 0.0, "plane": -0.3838109799999999, "residual": 0.0, "u": 13}], "decision": "keep", "n": 10, "ray": ["coarse1", 1, "span"], "size": 12}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b073zrs8tr`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 12 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/7 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 11026, 'max_short_mm': 32.4393, 'phantom_cells': 0, 'max_phantom_mm': 1.6092}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 14.5245, 'phantom_cells': 0, 'max_phantom_mm': 3.4808}.

- #1 at [55, 3]: 2292 cells, 328.897 cm³ deficit, accepted, 1 hulls.
- #2 at [55, 7]: 8278 cells, 1466.270 cm³ deficit, accepted, 1 hulls.
- #3 at [134, 26]: 452 cells, 48.948 cm³ deficit, accepted, 1 hulls.
- #4 at [191, 120]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #5 at [210, 120]: 1 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #6 at [213, 4]: 1 cells, 0.279 cm³ deficit, no 3x3, 0 hulls.
- #7 at [214, 5]: 1 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 15 convex hulls including 3 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
