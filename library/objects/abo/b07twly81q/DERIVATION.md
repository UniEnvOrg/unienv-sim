# ABO B07TWLY81Q: charcoal upholstered stool with dark wooden legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 32 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 47 → 48 (budget 64). Lost through-rays and signed premature hits: 13 → 8. Baseline covered scan area 2.2256588 of 2.2261030 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,140,1,18,18,1,-0.14745447599999995,13,8,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07b78ly2f`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/8 patches, 3 hulls; skipped 4 without a hit and 2 with d>80 mm. Before {'missing': 4, 'short_cells': 593, 'max_short_mm': 92.6744, 'phantom_cells': 1350, 'max_phantom_mm': 65.877}; after {'missing': 4, 'short_cells': 38, 'max_short_mm': 92.6744, 'phantom_cells': 1350, 'max_phantom_mm': 65.877}.

- #1 at [41, 82]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #2 at [45, 83]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #3 at [49, 84]: 291 cells, 65.879 cm³ deficit, accepted, 1 hulls.
- #4 at [65, 4]: 60 cells, 28.781 cm³ deficit, accepted, 1 hulls.
- #5 at [92, 97]: 13 cells, 3.553 cm³ deficit, no 3x3, 0 hulls.
- #6 at [94, 0]: 3 cells, 0.548 cm³ deficit, no 3x3, 0 hulls.
- #7 at [95, 3]: 18 cells, 5.017 cm³ deficit, no 3x3, 0 hulls.
- #8 at [114, 6]: 204 cells, 107.151 cm³ deficit, accepted, 1 hulls.
back: 3/6 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1265, 'max_short_mm': 8.7422, 'phantom_cells': 367, 'max_phantom_mm': 9.7863}; after {'missing': 0, 'short_cells': 28, 'max_short_mm': 7.494, 'phantom_cells': 367, 'max_phantom_mm': 9.7863}.

- #1 at [2, 201]: 2 cells, 0.234 cm³ deficit, no 3x3, 0 hulls.
- #2 at [6, 173]: 542 cells, 84.171 cm³ deficit, accepted, 1 hulls.
- #3 at [8, 206]: 22 cells, 3.267 cm³ deficit, no 3x3, 0 hulls.
- #4 at [57, 201]: 4 cells, 0.421 cm³ deficit, no 3x3, 0 hulls.
- #5 at [59, 174]: 649 cells, 92.824 cm³ deficit, accepted, 1 hulls.
- #6 at [59, 204]: 46 cells, 6.033 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 54 convex hulls including 6 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
