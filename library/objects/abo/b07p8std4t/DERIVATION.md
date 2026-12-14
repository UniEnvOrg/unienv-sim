# ABO B07P8STD4T: amazon brand – stone & beam bradbury chesterfield tufted loveseat sofa couch, pepper

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 32 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 21 → 6. Baseline covered scan area 11.4487876 of 11.5173799 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,108,1,21,21,1,0.0,21,6,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 49 unchanged existing pieces + 15 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/4 patches, 10 hulls; skipped 0 without a hit and 168 with d>80 mm. Before {'missing': 0, 'short_cells': 16449, 'max_short_mm': 141.8701, 'phantom_cells': 8699, 'max_phantom_mm': 199.7357}; after {'missing': 0, 'short_cells': 401, 'max_short_mm': 141.459, 'phantom_cells': 8699, 'max_phantom_mm': 199.7357}.

- #1 at [72, 74]: 15066 cells, 3223.617 cm³ deficit, accepted, 8 hulls.
- #2 at [72, 206]: 970 cells, 145.336 cm³ deficit, accepted, 2 hulls.
- #3 at [162, 67]: 186 cells, 87.937 cm³ deficit, remaining budget, 0 hulls.
- #4 at [173, 324]: 59 cells, 49.035 cm³ deficit, remaining budget, 0 hulls.
back: 1/12 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1537, 'max_short_mm': 26.3207, 'phantom_cells': 3315, 'max_phantom_mm': 63.7628}; after {'missing': 0, 'short_cells': 978, 'max_short_mm': 26.3207, 'phantom_cells': 3317, 'max_phantom_mm': 63.7628}.

- #1 at [62, 142]: 46 cells, 5.529 cm³ deficit, remaining budget, 0 hulls.
- #2 at [96, 130]: 559 cells, 158.413 cm³ deficit, accepted, 5 hulls.
- #3 at [123, 121]: 22 cells, 2.388 cm³ deficit, remaining budget, 0 hulls.
- #4 at [176, 140]: 83 cells, 11.922 cm³ deficit, remaining budget, 0 hulls.
- #5 at [197, 150]: 6 cells, 0.852 cm³ deficit, no 3x3, 0 hulls.
- #6 at [211, 144]: 39 cells, 5.857 cm³ deficit, remaining budget, 0 hulls.
- #7 at [238, 125]: 378 cells, 79.828 cm³ deficit, remaining budget, 0 hulls.
- #8 at [272, 121]: 24 cells, 2.683 cm³ deficit, remaining budget, 0 hulls.
- #9 at [284, 137]: 135 cells, 30.029 cm³ deficit, remaining budget, 0 hulls.
- #10 at [303, 116]: 162 cells, 24.044 cm³ deficit, remaining budget, 0 hulls.
- #11 at [320, 140]: 67 cells, 9.469 cm³ deficit, remaining budget, 0 hulls.
- #12 at [335, 132]: 16 cells, 3.352 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 15 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
