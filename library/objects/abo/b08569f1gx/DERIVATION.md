# ABO B08569F1GX: grey green chair with curved arms

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 36 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 96 → 30. Baseline covered scan area 1.7219699 of 1.7219699 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,155,1,20,20,1,-0.117751288,96,71,keep
fine0,155,1,0,0,1,-0.117751288,71,62,keep
fine0,217,1,48,46,1,-0.176626932,62,53,keep
fine0,156,1,22,49,1,-0.058875644,53,49,keep
fine0,157,1,23,55,1,0.0,49,45,keep
fine0,237,1,52,47,2,0.6888961934999998,45,39,keep
fine0,158,1,24,57,2,0.46601801324999986,39,39,no_gain
fine0,165,1,24,57,2,0.48627966599999983,39,30,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hsbd885`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 55 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/10 patches, 2 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 226, 'max_short_mm': 17.0906, 'phantom_cells': 3199, 'max_phantom_mm': 98.124}; after {'missing': 5, 'short_cells': 22, 'max_short_mm': 16.2879, 'phantom_cells': 3199, 'max_phantom_mm': 98.124}.

- #1 at [82, 54]: 51 cells, 5.937 cm³ deficit, accepted, 1 hulls.
- #2 at [86, 45]: 12 cells, 1.285 cm³ deficit, no 3x3, 0 hulls.
- #3 at [89, 104]: 2 cells, 0.284 cm³ deficit, no 3x3, 0 hulls.
- #4 at [93, 3]: 2 cells, 0.363 cm³ deficit, no 3x3, 0 hulls.
- #5 at [96, 113]: 1 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #6 at [97, 4]: 1 cells, 0.250 cm³ deficit, no 3x3, 0 hulls.
- #7 at [99, 112]: 1 cells, 0.407 cm³ deficit, no 3x3, 0 hulls.
- #8 at [100, 5]: 1 cells, 0.247 cm³ deficit, no 3x3, 0 hulls.
- #9 at [112, 61]: 153 cells, 40.246 cm³ deficit, accepted, 1 hulls.
- #10 at [114, 19]: 2 cells, 0.286 cm³ deficit, no 3x3, 0 hulls.
back: 1/15 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 130, 'max_short_mm': 22.6537, 'phantom_cells': 1521, 'max_phantom_mm': 46.0031}; after {'missing': 0, 'short_cells': 91, 'max_short_mm': 22.6537, 'phantom_cells': 1521, 'max_phantom_mm': 46.0031}.

- #1 at [11, 147]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #2 at [12, 148]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #3 at [13, 150]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #4 at [20, 154]: 1 cells, 0.183 cm³ deficit, no 3x3, 0 hulls.
- #5 at [23, 155]: 3 cells, 0.561 cm³ deficit, no 3x3, 0 hulls.
- #6 at [26, 156]: 26 cells, 7.454 cm³ deficit, no 3x3, 0 hulls.
- #7 at [47, 150]: 39 cells, 5.449 cm³ deficit, accepted, 1 hulls.
- #8 at [61, 156]: 50 cells, 8.795 cm³ deficit, no 3x3, 0 hulls.
- #9 at [93, 155]: 2 cells, 0.292 cm³ deficit, no 3x3, 0 hulls.
- #10 at [97, 154]: 1 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #11 at [99, 153]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #12 at [104, 150]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #13 at [105, 149]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #14 at [107, 147]: 1 cells, 0.126 cm³ deficit, no 3x3, 0 hulls.
- #15 at [108, 145]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 58 convex hulls including 3 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
