# ABO B07DYJ8J4Z: brown metal dining chair with a wooden seat

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

47 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 24 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 23 → 47 (budget 64). Lost through-rays and signed premature hits: 625 → 19. Baseline covered scan area 0.9452542 of 0.9452542 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,2,span,7,7,1,-0.12637127439999996,625,538,keep
coarse0,6,span,8,24,2,0.10966022469999998,538,486,keep
coarse0,16,span,9,26,1,-0.09477845579999997,486,417,keep
coarse0,18,span,10,28,1,-0.03159281859999999,417,378,keep
coarse1,3,span,7,23,0,-0.11173963079999996,378,372,keep
coarse0,21,span,12,30,2,0.26993286079999995,372,338,keep
coarse1,9,span,8,32,2,0.10966022469999998,338,338,no_gain
coarse1,18,span,8,32,2,0.26993286079999995,338,337,keep
fine0,55,1,13,33,2,0.16870803799999995,337,337,no_gain
fine0,62,1,13,33,2,0.18979654274999994,337,337,no_gain
fine0,69,1,13,33,2,0.21088504749999992,337,337,no_gain
fine0,76,1,13,33,2,0.2319735522499999,337,337,no_gain
fine0,83,1,13,33,2,0.25306205699999995,337,337,no_gain
fine1,36,span,13,33,0,-0.10641869599999998,337,300,keep
fine1,0,span,10,25,0,-0.15962804399999997,300,289,keep
coarse1,9,span,8,35,0,0.11173963080000002,289,260,keep
fine1,3,0,12,40,0,0.0,260,178,keep
fine0,90,1,18,34,1,0.13539779399999996,178,176,keep
fine1,48,span,17,38,0,0.15962804399999997,176,116,keep
fine0,97,1,20,46,2,0.2952390664999999,116,116,no_gain
fine1,86,span,20,46,0,-0.05320934799999999,116,115,keep
fine1,86,span,10,36,0,-0.05320934799999999,115,97,keep
fine0,96,span,20,45,1,0.09026519599999996,97,86,keep
fine1,64,0,15,27,0,-0.10641869599999998,86,69,keep
fine1,93,span,22,54,0,-0.05320934799999999,69,50,keep
fine1,97,span,11,52,0,0.15962804399999997,50,47,keep
fine1,97,span,26,50,0,0.15962804399999997,47,36,keep
depth-z,7973,early,22,53,0,0.001985423432835809,3915,2691,keep
depth-z,4491,early,18,29,0,0.0099271171641791,2691,1845,keep
depth-y,11605,early,11,59,0,0.05757727955223879,839,790,keep
depth+y,11605,early,29,61,0,0.05757727955223879,790,251,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 464.53 cm² (27.580%), -y early 78.10 cm² (10.936%), +y early 72.71 cm² (10.180%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b07gnf6q9l`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 47 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/16 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 31, 'max_short_mm': 34.0412, 'phantom_cells': 0, 'max_phantom_mm': 2.4148}; after {'missing': 0, 'short_cells': 31, 'max_short_mm': 34.0412, 'phantom_cells': 0, 'max_phantom_mm': 2.4148}.

- #1 at [35, 16]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #2 at [40, 15]: 2 cells, 0.332 cm³ deficit, no 3x3, 0 hulls.
- #3 at [41, 74]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #4 at [44, 75]: 3 cells, 0.692 cm³ deficit, no 3x3, 0 hulls.
- #5 at [45, 13]: 7 cells, 3.115 cm³ deficit, no 3x3, 0 hulls.
- #6 at [47, 76]: 5 cells, 2.032 cm³ deficit, no 3x3, 0 hulls.
- #7 at [53, 13]: 1 cells, 0.168 cm³ deficit, no 3x3, 0 hulls.
- #8 at [59, 12]: 2 cells, 0.302 cm³ deficit, no 3x3, 0 hulls.
- #9 at [66, 11]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #10 at [92, 10]: 1 cells, 0.173 cm³ deficit, no 3x3, 0 hulls.
- #11 at [94, 78]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #12 at [97, 19]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #13 at [97, 71]: 1 cells, 0.169 cm³ deficit, no 3x3, 0 hulls.
- #14 at [98, 66]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #15 at [99, 41]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.
- #16 at [99, 48]: 2 cells, 0.257 cm³ deficit, no 3x3, 0 hulls.
back: 0/0 patches, 0 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 0, 'max_short_mm': 2.7023, 'phantom_cells': 892, 'max_phantom_mm': 7.7925}; after {'missing': 1, 'short_cells': 0, 'max_short_mm': 2.7023, 'phantom_cells': 892, 'max_phantom_mm': 7.7925}.



## Release checks

Final proxy: 47 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
