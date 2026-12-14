# ABO B07TZRKLXL: cream chair with an open back and low arms

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 15 → 26 (budget 64). Lost through-rays and signed premature hits: 180 → 35. Baseline covered scan area 1.6047459 of 1.6047459 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,45,span,2,2,2,0.6047841455999998,180,145,keep
coarse1,27,span,2,15,0,-0.20295869999999996,145,144,keep
fine0,147,1,3,18,1,-0.16802099399999995,144,137,keep
fine0,148,0,4,20,1,-0.11201399599999998,137,126,keep
fine0,196,1,6,16,1,-0.16802099399999995,126,112,keep
fine0,150,0,5,22,1,0.0,112,96,keep
fine0,198,1,8,24,1,-0.05600699799999999,96,73,keep
fine0,151,0,6,26,1,0.056006997999999975,73,64,keep
fine0,152,0,7,30,2,0.4619878889999998,64,60,keep
fine0,200,1,11,28,1,0.056006997999999975,60,45,keep
fine0,160,1,8,32,1,0.16802099399999995,45,35,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075ymy27c`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 26 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/15 patches, 8 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1768, 'max_short_mm': 33.6185, 'phantom_cells': 182, 'max_phantom_mm': 290.1179}; after {'missing': 0, 'short_cells': 101, 'max_short_mm': 25.6424, 'phantom_cells': 182, 'max_phantom_mm': 290.1179}.

- #1 at [29, 46]: 236 cells, 27.680 cm³ deficit, accepted, 1 hulls.
- #2 at [31, 26]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #3 at [32, 25]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.
- #4 at [34, 23]: 2 cells, 0.267 cm³ deficit, no 3x3, 0 hulls.
- #5 at [36, 17]: 81 cells, 18.030 cm³ deficit, accepted, 1 hulls.
- #6 at [42, 88]: 70 cells, 12.842 cm³ deficit, no 3x3, 0 hulls.
- #7 at [69, 27]: 484 cells, 53.335 cm³ deficit, accepted, 1 hulls.
- #8 at [73, 66]: 342 cells, 37.751 cm³ deficit, accepted, 1 hulls.
- #9 at [80, 95]: 4 cells, 0.553 cm³ deficit, no 3x3, 0 hulls.
- #10 at [86, 96]: 2 cells, 0.224 cm³ deficit, no 3x3, 0 hulls.
- #11 at [89, 97]: 42 cells, 9.866 cm³ deficit, accepted, 3 hulls.
- #12 at [91, 11]: 11 cells, 2.897 cm³ deficit, no 3x3, 0 hulls.
- #13 at [101, 26]: 482 cells, 85.380 cm³ deficit, accepted, 1 hulls.
- #14 at [103, 10]: 6 cells, 2.069 cm³ deficit, no 3x3, 0 hulls.
- #15 at [110, 13]: 4 cells, 0.685 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 200, 'max_short_mm': 14.434, 'phantom_cells': 1974, 'max_phantom_mm': 52.3537}; after {'missing': 0, 'short_cells': 10, 'max_short_mm': 5.7675, 'phantom_cells': 1974, 'max_phantom_mm': 52.3537}.

- #1 at [9, 150]: 97 cells, 21.169 cm³ deficit, accepted, 1 hulls.
- #2 at [67, 153]: 10 cells, 1.286 cm³ deficit, no 3x3, 0 hulls.
- #3 at [92, 148]: 93 cells, 17.325 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 36 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
