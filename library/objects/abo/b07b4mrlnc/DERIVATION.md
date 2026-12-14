# ABO B07B4MRLNC: navy blue armchair with channel upholstery and slim gold coloured legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

25 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 19 → 25 (budget 64). Lost through-rays and signed premature hits: 162 → 0. Baseline covered scan area 5.1531204 of 5.1531204 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,50,0,4,4,1,-0.18938349599999996,162,101,keep
fine0,51,0,5,20,1,-0.09469174799999998,101,80,keep
fine0,55,1,6,22,2,0.15857232799999996,80,77,keep
fine0,153,1,7,24,2,0.43607390199999985,77,78,no_gain
fine0,160,1,7,24,2,0.45589544299999984,77,77,no_gain
fine0,165,1,7,24,2,0.47571698399999984,77,77,no_gain
fine0,172,1,7,24,2,0.4955385249999999,77,78,no_gain
fine0,179,1,7,24,2,0.515360066,77,77,no_gain
fine0,186,1,7,24,2,0.5351816069999998,77,77,no_gain
fine0,193,1,7,24,2,0.5550031479999998,77,77,no_gain
fine0,200,1,7,24,2,0.5748246889999998,77,77,no_gain
fine0,207,1,7,24,2,0.5946462299999998,77,77,no_gain
fine0,214,1,7,24,2,0.6144677709999998,77,77,no_gain
fine0,221,1,7,24,2,0.6342893119999998,77,77,no_gain
fine0,227,1,7,24,2,0.6541108529999998,77,78,no_gain
fine0,234,1,7,24,2,0.6739323939999998,77,78,no_gain
fine0,241,1,7,24,2,0.6937539349999998,77,77,no_gain
fine0,248,1,7,24,2,0.7135754759999997,77,77,no_gain
fine0,255,1,7,24,2,0.7333970169999998,77,77,no_gain
fine0,262,1,7,24,2,0.7532185579999998,77,77,no_gain
fine0,269,1,7,24,2,0.7730400989999998,77,77,no_gain
fine0,154,1,4,19,2,0.45589544299999984,77,81,no_gain
fine0,161,1,4,19,2,0.47571698399999984,77,77,no_gain
fine0,168,1,4,19,2,0.4955385249999999,77,77,no_gain
fine0,175,1,4,19,2,0.515360066,77,77,no_gain
fine0,182,1,4,19,2,0.5351816069999998,77,77,no_gain
fine0,189,1,4,19,2,0.5550031479999998,77,77,no_gain
fine0,196,1,4,19,2,0.5748246889999998,77,77,no_gain
fine0,203,1,4,19,2,0.5946462299999998,77,77,no_gain
fine0,210,1,4,19,2,0.6144677709999998,77,77,no_gain
fine0,217,1,4,19,2,0.6342893119999998,77,77,no_gain
fine0,224,1,4,19,2,0.6541108529999998,77,77,no_gain
fine0,231,1,4,19,2,0.6739323939999998,77,77,no_gain
fine0,238,1,4,19,2,0.6937539349999998,77,77,no_gain
fine0,245,1,4,19,2,0.7135754759999997,77,77,no_gain
fine0,252,1,4,19,2,0.7333970169999998,77,77,no_gain
fine0,259,1,4,19,2,0.7532185579999998,77,77,no_gain
fine0,266,1,4,19,2,0.7730400989999998,77,77,no_gain
fine1,49,span,4,19,0,-0.26300936099999994,77,73,keep
fine0,154,1,5,26,2,0.45589544299999984,73,73,no_gain
fine0,161,1,5,26,2,0.47571698399999984,73,73,no_gain
fine0,168,1,5,26,2,0.4955385249999999,73,73,no_gain
fine0,175,1,5,26,2,0.515360066,73,73,no_gain
fine0,182,1,5,26,2,0.5351816069999998,73,73,no_gain
fine0,189,1,5,26,2,0.5550031479999998,73,73,no_gain
fine0,196,1,5,26,2,0.5748246889999998,73,73,no_gain
fine0,203,1,5,26,2,0.5946462299999998,73,73,no_gain
fine0,210,1,5,26,2,0.6144677709999998,73,73,no_gain
fine0,217,1,5,26,2,0.6342893119999998,73,73,no_gain
fine0,224,1,5,26,2,0.6541108529999998,73,73,no_gain
fine0,231,1,5,26,2,0.6739323939999998,73,73,no_gain
fine0,238,1,5,26,2,0.6937539349999998,73,73,no_gain
fine0,245,1,5,26,2,0.7135754759999997,73,73,no_gain
fine0,252,1,5,26,2,0.7333970169999998,73,73,no_gain
fine0,259,1,5,26,2,0.7532185579999998,73,73,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 16, "before": 73, "block": [8], "coverage": 1.0000000000000002, "cuts": [{"axis": 1, "direction": "short", "hit": true, "initial": 0.7342992082719414, "k": 8, "miss": 0.0, "plane": 0.2840752439999999, "residual": 0.284393921, "u": 24}], "decision": "keep", "n": 23, "ray": ["fine0", 153, "1"], "size": 24}
{"after": 0, "before": 16, "block": [5], "coverage": 1.0000000000000002, "cuts": [{"axis": 1, "direction": "short", "hit": true, "initial": 0.46220522724567276, "k": 5, "miss": 0.0, "plane": -0.2840752439999999, "residual": 0.114075788, "u": 26}], "decision": "keep", "n": 24, "ray": ["fine0", 154, "1"], "size": 25}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Independent design at native dimensions. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 25 unchanged existing pieces + 18 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/2 patches, 11 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 9293, 'max_short_mm': 24.0657, 'phantom_cells': 252, 'max_phantom_mm': 400.4936}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9898, 'phantom_cells': 252, 'max_phantom_mm': 400.4936}.

- #1 at [59, 33]: 9254 cells, 2410.175 cm³ deficit, accepted, 10 hulls.
- #2 at [59, 144]: 39 cells, 6.188 cm³ deficit, accepted, 1 hulls.
back: 4/5 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2366, 'max_short_mm': 35.3167, 'phantom_cells': 509, 'max_phantom_mm': 459.1794}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 5.806, 'phantom_cells': 509, 'max_phantom_mm': 459.1794}.

- #1 at [37, 105]: 1748 cells, 479.698 cm³ deficit, accepted, 3 hulls.
- #2 at [116, 150]: 116 cells, 52.590 cm³ deficit, accepted, 2 hulls.
- #3 at [122, 121]: 479 cells, 76.149 cm³ deficit, accepted, 1 hulls.
- #4 at [123, 147]: 12 cells, 1.232 cm³ deficit, accepted, 1 hulls.
- #5 at [144, 108]: 11 cells, 1.292 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 43 convex hulls including 18 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Removed explicit identity base-colour factors on the two GLB materials before legacy atlas conversion. The two 2048 px base-colour tiles reproduce the source RGB exactly.
