# ABO B084W349NK: amazon brand – stone & beam morgan faux leather memory-swivel barstool, black

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 11 → 3. Baseline covered scan area 1.6358262 of 1.6646593 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth+z,9985,early,35,35,1,0.0,1162,8,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 181.89 cm² (7.023%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b084w32t5b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 49 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/14 patches, 11 hulls; skipped 17 without a hit and 3 with d>80 mm. Before {'missing': 17, 'short_cells': 976, 'max_short_mm': 492.1039, 'phantom_cells': 470, 'max_phantom_mm': 29.9397}; after {'missing': 17, 'short_cells': 41, 'max_short_mm': 492.1039, 'phantom_cells': 476, 'max_phantom_mm': 29.9397}.

- #1 at [34, 27]: 2 cells, 0.336 cm³ deficit, no 3x3, 0 hulls.
- #2 at [38, 22]: 167 cells, 32.362 cm³ deficit, accepted, 5 hulls.
- #3 at [42, 79]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #4 at [42, 83]: 212 cells, 38.084 cm³ deficit, accepted, 3 hulls.
- #5 at [43, 80]: 3 cells, 0.386 cm³ deficit, no 3x3, 0 hulls.
- #6 at [46, 10]: 85 cells, 25.650 cm³ deficit, accepted, 1 hulls.
- #7 at [47, 9]: 4 cells, 0.509 cm³ deficit, no 3x3, 0 hulls.
- #8 at [47, 93]: 6 cells, 0.883 cm³ deficit, no 3x3, 0 hulls.
- #9 at [55, 100]: 2 cells, 0.223 cm³ deficit, no 3x3, 0 hulls.
- #10 at [57, 101]: 2 cells, 0.219 cm³ deficit, no 3x3, 0 hulls.
- #11 at [59, 100]: 9 cells, 1.001 cm³ deficit, no 3x3, 0 hulls.
- #12 at [60, 4]: 9 cells, 1.030 cm³ deficit, no 3x3, 0 hulls.
- #13 at [82, 10]: 102 cells, 23.270 cm³ deficit, accepted, 1 hulls.
- #14 at [107, 14]: 369 cells, 113.698 cm³ deficit, accepted, 1 hulls.
back: 1/7 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 35, 'max_short_mm': 6.0823, 'phantom_cells': 1463, 'max_phantom_mm': 17.4864}; after {'missing': 0, 'short_cells': 16, 'max_short_mm': 6.0823, 'phantom_cells': 1463, 'max_phantom_mm': 17.4864}.

- #1 at [3, 201]: 4 cells, 0.455 cm³ deficit, no 3x3, 0 hulls.
- #2 at [41, 207]: 1 cells, 0.111 cm³ deficit, no 3x3, 0 hulls.
- #3 at [67, 203]: 8 cells, 0.996 cm³ deficit, no 3x3, 0 hulls.
- #4 at [89, 203]: 19 cells, 2.109 cm³ deficit, accepted, 1 hulls.
- #5 at [100, 203]: 1 cells, 0.133 cm³ deficit, no 3x3, 0 hulls.
- #6 at [101, 202]: 1 cells, 0.152 cm³ deficit, no 3x3, 0 hulls.
- #7 at [102, 201]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 61 convex hulls including 12 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
