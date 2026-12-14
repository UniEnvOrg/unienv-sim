# ABO B07QXY5X2Z: amazon brand - movian scutari - 3 seater sofa bed, blue velvet

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 14 → 15 (budget 64). Lost through-rays and signed premature hits: 30 → 0. Baseline covered scan area 8.4154528 of 8.4161728 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,30,span,9,9,2,0.4373685185999999,30,0,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07r3cyrx5`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 15 unchanged existing pieces + 23 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 13/15 patches, 14 hulls; skipped 12 without a hit and 14 with d>80 mm. Before {'missing': 12, 'short_cells': 2392, 'max_short_mm': 122.7769, 'phantom_cells': 3935, 'max_phantom_mm': 41.7012}; after {'missing': 12, 'short_cells': 39, 'max_short_mm': 122.7769, 'phantom_cells': 3935, 'max_phantom_mm': 41.7012}.

- #1 at [61, 353]: 521 cells, 177.546 cm³ deficit, accepted, 1 hulls.
- #2 at [73, 2]: 497 cells, 202.647 cm³ deficit, accepted, 1 hulls.
- #3 at [74, 298]: 75 cells, 7.741 cm³ deficit, accepted, 1 hulls.
- #4 at [115, 293]: 310 cells, 33.490 cm³ deficit, accepted, 1 hulls.
- #5 at [119, 256]: 135 cells, 14.099 cm³ deficit, accepted, 1 hulls.
- #6 at [125, 220]: 16 cells, 1.614 cm³ deficit, no 3x3, 0 hulls.
- #7 at [139, 58]: 48 cells, 4.930 cm³ deficit, accepted, 1 hulls.
- #8 at [158, 57]: 9 cells, 0.954 cm³ deficit, no 3x3, 0 hulls.
- #9 at [160, 202]: 103 cells, 24.210 cm³ deficit, accepted, 1 hulls.
- #10 at [160, 241]: 246 cells, 58.221 cm³ deficit, accepted, 2 hulls.
- #11 at [160, 321]: 91 cells, 22.908 cm³ deficit, accepted, 1 hulls.
- #12 at [161, 42]: 71 cells, 19.060 cm³ deficit, accepted, 1 hulls.
- #13 at [161, 82]: 81 cells, 20.354 cm³ deficit, accepted, 1 hulls.
- #14 at [161, 122]: 83 cells, 20.510 cm³ deficit, accepted, 1 hulls.
- #15 at [161, 161]: 92 cells, 22.816 cm³ deficit, accepted, 1 hulls.
back: 1/2 patches, 9 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 15248, 'max_short_mm': 71.7721, 'phantom_cells': 66, 'max_phantom_mm': 6.3125}; after {'missing': 2, 'short_cells': 35, 'max_short_mm': 5.32, 'phantom_cells': 66, 'max_phantom_mm': 6.3125}.

- #1 at [2, 95]: 15227 cells, 3012.540 cm³ deficit, accepted, 9 hulls.
- #2 at [51, 160]: 21 cells, 2.407 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 38 convex hulls including 23 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel. Fixed furniture in the scanned configuration only; no articulated motion.
