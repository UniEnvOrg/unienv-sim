# ABO B08568W6MS: amazon brand – rivet decatur modern faux leather kitchen counter-height stool, tan brown

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

46 bounded convex pieces. Connected components subdivided by 40 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 44 → 46 (budget 64). Lost through-rays and signed premature hits: 74 → 8. Baseline covered scan area 1.4813417 of 1.4813417 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,1,span,24,24,0,-0.19450759299999995,74,23,keep
fine1,0,span,12,12,0,-0.16672079399999998,23,8,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hsjy1jm`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 46 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/15 patches, 4 hulls; skipped 91 without a hit and 0 with d>80 mm. Before {'missing': 91, 'short_cells': 3543, 'max_short_mm': 63.0274, 'phantom_cells': 0, 'max_phantom_mm': 2.7786}; after {'missing': 91, 'short_cells': 68, 'max_short_mm': 22.6713, 'phantom_cells': 0, 'max_phantom_mm': 3.0202}.

- #1 at [28, 1]: 14 cells, 4.273 cm³ deficit, no 3x3, 0 hulls.
- #2 at [29, 0]: 3251 cells, 620.543 cm³ deficit, accepted, 1 hulls.
- #3 at [30, 86]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #4 at [31, 7]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #5 at [31, 85]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #6 at [32, 8]: 100 cells, 11.280 cm³ deficit, accepted, 1 hulls.
- #7 at [32, 74]: 7 cells, 0.977 cm³ deficit, no 3x3, 0 hulls.
- #8 at [33, 72]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #9 at [34, 27]: 3 cells, 0.523 cm³ deficit, no 3x3, 0 hulls.
- #10 at [34, 57]: 23 cells, 2.564 cm³ deficit, no 3x3, 0 hulls.
- #11 at [39, 43]: 42 cells, 4.396 cm³ deficit, accepted, 1 hulls.
- #12 at [62, 12]: 80 cells, 9.016 cm³ deficit, accepted, 1 hulls.
- #13 at [86, 32]: 5 cells, 0.503 cm³ deficit, no 3x3, 0 hulls.
- #14 at [94, 89]: 11 cells, 1.493 cm³ deficit, no 3x3, 0 hulls.
- #15 at [95, 85]: 3 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 4 hulls; skipped 3 without a hit and 0 with d>80 mm. Before {'missing': 3, 'short_cells': 2264, 'max_short_mm': 19.7625, 'phantom_cells': 0, 'max_phantom_mm': 3.9072}; after {'missing': 3, 'short_cells': 1, 'max_short_mm': 4.8901, 'phantom_cells': 0, 'max_phantom_mm': 3.9072}.

- #1 at [3, 148]: 156 cells, 30.335 cm³ deficit, accepted, 1 hulls.
- #2 at [4, 142]: 88 cells, 12.470 cm³ deficit, accepted, 1 hulls.
- #3 at [5, 142]: 2019 cells, 465.948 cm³ deficit, accepted, 2 hulls.
- #4 at [85, 184]: 1 cells, 0.122 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 54 convex hulls including 8 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
