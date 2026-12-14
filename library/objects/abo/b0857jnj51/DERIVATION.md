# ABO B0857JNJ51: amazon brand – stone & beam beech wishbone counter-height barstool, natural

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 19 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 25 → 4. Baseline covered scan area 1.5960127 of 1.5960127 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,220,0,17,17,2,0.8543722159999997,25,25,no_gain
fine0,227,0,17,17,2,0.8810713477499997,25,25,no_gain
fine0,234,0,17,17,2,0.9077704794999998,25,25,no_gain
fine0,241,0,17,17,2,0.9344696112499997,25,25,no_gain
fine0,248,0,17,17,2,0.9611687429999997,25,25,no_gain
fine0,255,0,17,17,2,0.9878678747499997,25,25,no_gain
fine0,262,0,17,17,2,1.0145670064999996,25,25,no_gain
fine1,179,span,29,29,0,0.05609486699999998,25,21,keep
fine1,254,1,12,12,2,0.9878678747499997,21,20,keep
fine1,254,0,11,11,2,0.9878678747499997,20,18,keep
fine0,188,1,42,39,1,0.17220016199999996,18,18,no_gain
fine0,182,1,27,25,1,-0.17220016199999996,18,18,no_gain
fine0,187,0,6,6,1,0.11480010799999996,18,18,no_gain
fine0,183,0,0,0,1,-0.11480010799999998,18,18,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 4, "before": 18, "block": [19], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.009214017208749967, "k": 19, "miss": 0.0, "plane": 0.0, "residual": 0.0, "u": 17}], "decision": "keep", "n": 51, "ray": ["fine0", 220, "0"], "size": 52}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0857jnj57`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 52 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/12 patches, 1 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 59, 'max_short_mm': 12.3774, 'phantom_cells': 1296, 'max_phantom_mm': 11.7227}; after {'missing': 3, 'short_cells': 39, 'max_short_mm': 12.3774, 'phantom_cells': 1296, 'max_phantom_mm': 11.7227}.

- #1 at [34, 29]: 1 cells, 0.153 cm³ deficit, no 3x3, 0 hulls.
- #2 at [42, 20]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #3 at [46, 19]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #4 at [66, 15]: 4 cells, 0.504 cm³ deficit, no 3x3, 0 hulls.
- #5 at [101, 15]: 21 cells, 3.448 cm³ deficit, no 3x3, 0 hulls.
- #6 at [101, 96]: 2 cells, 0.434 cm³ deficit, no 3x3, 0 hulls.
- #7 at [103, 95]: 20 cells, 3.280 cm³ deficit, accepted, 1 hulls.
- #8 at [104, 19]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #9 at [105, 94]: 2 cells, 0.233 cm³ deficit, no 3x3, 0 hulls.
- #10 at [107, 92]: 1 cells, 0.211 cm³ deficit, no 3x3, 0 hulls.
- #11 at [109, 32]: 2 cells, 0.242 cm³ deficit, no 3x3, 0 hulls.
- #12 at [111, 47]: 3 cells, 0.674 cm³ deficit, no 3x3, 0 hulls.
back: 0/1 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4, 'max_short_mm': 10.476, 'phantom_cells': 288, 'max_phantom_mm': 35.8225}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 10.476, 'phantom_cells': 288, 'max_phantom_mm': 35.8225}.

- #1 at [87, 206]: 4 cells, 0.895 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 53 convex hulls including 1 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
