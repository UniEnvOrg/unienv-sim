# ABO B07HSJX7YW: light grey dining chair with a tall back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

11 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 10 → 11 (budget 64). Lost through-rays and signed premature hits: 24 → 21. Baseline covered scan area 1.4434083 of 1.4434083 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,42,span,2,2,2,0.18076093874999993,24,24,no_gain
fine1,49,span,2,2,2,0.20658392999999994,24,24,no_gain
fine1,56,span,2,2,2,0.23240692124999993,24,24,no_gain
fine1,63,span,2,2,2,0.2582299124999999,24,24,no_gain
fine1,70,span,2,2,2,0.2840529037499999,24,24,no_gain
fine1,77,span,2,2,2,0.3098758949999999,24,24,no_gain
fine1,42,span,3,3,2,0.18076093874999993,24,24,no_gain
fine1,49,span,3,3,2,0.20658392999999994,24,24,no_gain
fine1,56,span,3,3,2,0.23240692124999993,24,24,no_gain
fine1,63,span,3,3,2,0.2582299124999999,24,24,no_gain
fine1,70,span,3,3,2,0.2840529037499999,24,24,no_gain
fine1,77,span,3,3,2,0.3098758949999999,24,24,no_gain
fine0,84,1,0,0,1,-0.13486599899999996,24,21,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hsbj7j9`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 11 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/8 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3198, 'max_short_mm': 17.4655, 'phantom_cells': 82, 'max_phantom_mm': 35.9772}; after {'missing': 0, 'short_cells': 114, 'max_short_mm': 17.4655, 'phantom_cells': 82, 'max_phantom_mm': 35.9772}.

- #1 at [43, 31]: 76 cells, 10.003 cm³ deficit, accepted, 1 hulls.
- #2 at [47, 2]: 2 cells, 0.245 cm³ deficit, no 3x3, 0 hulls.
- #3 at [49, 25]: 2379 cells, 419.813 cm³ deficit, accepted, 1 hulls.
- #4 at [58, 4]: 597 cells, 85.264 cm³ deficit, accepted, 1 hulls.
- #5 at [64, 2]: 36 cells, 3.962 cm³ deficit, no 3x3, 0 hulls.
- #6 at [107, 62]: 34 cells, 3.588 cm³ deficit, accepted, 1 hulls.
- #7 at [113, 85]: 11 cells, 2.255 cm³ deficit, no 3x3, 0 hulls.
- #8 at [118, 51]: 63 cells, 8.924 cm³ deficit, no 3x3, 0 hulls.
back: 3/3 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2024, 'max_short_mm': 27.4642, 'phantom_cells': 0, 'max_phantom_mm': 1.2493}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9996, 'phantom_cells': 0, 'max_phantom_mm': 1.2493}.

- #1 at [2, 179]: 1453 cells, 234.348 cm³ deficit, accepted, 1 hulls.
- #2 at [30, 139]: 477 cells, 53.050 cm³ deficit, accepted, 1 hulls.
- #3 at [82, 180]: 94 cells, 13.448 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 18 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
