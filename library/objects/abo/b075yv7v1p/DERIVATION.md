# ABO B075YV7V1P: tan faux leather dining chair with black legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 26 → 0. Baseline covered scan area 0.9810960 of 0.9810960 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,147,1,1,1,1,-0.14152511999999998,26,15,keep
depth+z,8328,early,3,2,1,0.0019989423728813405,1662,580,keep
depth+y,17118,early,2,49,0,-0.05168405297872339,580,334,keep
depth-y,17118,early,1,48,0,-0.05168405297872339,278,19,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 171.98 cm² (7.288%), +y early 44.88 cm² (7.079%), -y early 44.72 cm² (7.054%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b075yn3hn9`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 52 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/13 patches, 1 hulls; skipped 13 without a hit and 0 with d>80 mm. Before {'missing': 13, 'short_cells': 195, 'max_short_mm': 18.0828, 'phantom_cells': 915, 'max_phantom_mm': 16.6102}; after {'missing': 13, 'short_cells': 85, 'max_short_mm': 18.0828, 'phantom_cells': 915, 'max_phantom_mm': 16.6102}.

- #1 at [70, 4]: 38 cells, 6.557 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 90]: 3 cells, 0.354 cm³ deficit, no 3x3, 0 hulls.
- #3 at [82, 89]: 8 cells, 2.175 cm³ deficit, no 3x3, 0 hulls.
- #4 at [91, 88]: 1 cells, 0.441 cm³ deficit, no 3x3, 0 hulls.
- #5 at [95, 7]: 3 cells, 0.518 cm³ deficit, no 3x3, 0 hulls.
- #6 at [95, 87]: 1 cells, 0.452 cm³ deficit, no 3x3, 0 hulls.
- #7 at [97, 86]: 1 cells, 0.318 cm³ deficit, no 3x3, 0 hulls.
- #8 at [99, 85]: 2 cells, 0.512 cm³ deficit, no 3x3, 0 hulls.
- #9 at [104, 12]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #10 at [105, 13]: 8 cells, 2.474 cm³ deficit, no 3x3, 0 hulls.
- #11 at [105, 41]: 110 cells, 22.251 cm³ deficit, accepted, 1 hulls.
- #12 at [107, 19]: 16 cells, 3.848 cm³ deficit, no 3x3, 0 hulls.
- #13 at [110, 31]: 3 cells, 0.386 cm³ deficit, no 3x3, 0 hulls.
back: 2/11 patches, 2 hulls; skipped 8 without a hit and 0 with d>80 mm. Before {'missing': 8, 'short_cells': 155, 'max_short_mm': 9.4102, 'phantom_cells': 834, 'max_phantom_mm': 9.0855}; after {'missing': 8, 'short_cells': 28, 'max_short_mm': 9.4102, 'phantom_cells': 834, 'max_phantom_mm': 9.0855}.

- #1 at [8, 131]: 19 cells, 2.187 cm³ deficit, no 3x3, 0 hulls.
- #2 at [15, 158]: 1 cells, 0.235 cm³ deficit, no 3x3, 0 hulls.
- #3 at [16, 161]: 1 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #4 at [17, 164]: 1 cells, 0.162 cm³ deficit, no 3x3, 0 hulls.
- #5 at [19, 167]: 1 cells, 0.165 cm³ deficit, no 3x3, 0 hulls.
- #6 at [20, 168]: 44 cells, 7.933 cm³ deficit, accepted, 1 hulls.
- #7 at [63, 155]: 83 cells, 14.408 cm³ deficit, accepted, 1 hulls.
- #8 at [80, 153]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
- #9 at [83, 143]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #10 at [84, 137]: 2 cells, 0.263 cm³ deficit, no 3x3, 0 hulls.
- #11 at [85, 133]: 1 cells, 0.128 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 55 convex hulls including 3 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
