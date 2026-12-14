# ABO B073G6T3HT: amazon brand – stone & beam edgewood modern storage ottoman, sea blue

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

13 bounded convex pieces. Connected components subdivided by 1 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 9 → 13 (budget 64). Lost through-rays and signed premature hits: 41 → 3. Baseline covered scan area 3.6169381 of 3.6169381 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,2,span,0,0,1,-0.132588806,41,34,keep
coarse0,8,span,1,10,1,0.06629440299999997,34,32,keep
coarse0,10,span,2,12,2,0.061609691,32,32,no_gain
coarse1,1,span,2,12,0,-0.32989106149999997,32,12,keep
coarse1,1,span,0,9,0,-0.32989106149999997,12,3,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b073g6gtqp`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 13 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/5 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3420, 'max_short_mm': 8.1309, 'phantom_cells': 0, 'max_phantom_mm': 3.0027}; after {'missing': 0, 'short_cells': 40, 'max_short_mm': 5.3605, 'phantom_cells': 0, 'max_phantom_mm': 3.0027}.

- #1 at [47, 17]: 1202 cells, 148.489 cm³ deficit, accepted, 1 hulls.
- #2 at [48, 89]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #3 at [49, 58]: 1653 cells, 204.570 cm³ deficit, accepted, 1 hulls.
- #4 at [122, 5]: 39 cells, 4.688 cm³ deficit, no 3x3, 0 hulls.
- #5 at [172, 15]: 525 cells, 73.900 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 16 convex hulls including 3 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
