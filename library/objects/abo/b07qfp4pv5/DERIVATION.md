# ABO B07QFP4PV5: amazon brand – rivet brooker down-filled mid-century sofa, quarry

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 12 → 15 (budget 64). Lost through-rays and signed premature hits: 191 → 12. Baseline covered scan area 12.7094117 of 12.7182217 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,44,span,1,1,0,-0.06827478559999994,191,69,keep
fine0,73,1,2,13,1,0.0,69,31,keep
fine0,80,1,1,12,1,0.0,31,12,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 15 unchanged existing pieces + 18 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/8 patches, 11 hulls; skipped 72 without a hit and 104 with d>80 mm. Before {'missing': 72, 'short_cells': 12157, 'max_short_mm': 147.9622, 'phantom_cells': 11730, 'max_phantom_mm': 117.5593}; after {'missing': 72, 'short_cells': 87, 'max_short_mm': 145.7819, 'phantom_cells': 11950, 'max_phantom_mm': 117.5593}.

- #1 at [68, 34]: 11219 cells, 3405.503 cm³ deficit, accepted, 8 hulls.
- #2 at [70, 199]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
- #3 at [72, 185]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #4 at [85, 257]: 388 cells, 66.366 cm³ deficit, accepted, 1 hulls.
- #5 at [88, 101]: 185 cells, 22.439 cm³ deficit, accepted, 1 hulls.
- #6 at [146, 74]: 256 cells, 31.313 cm³ deficit, accepted, 1 hulls.
- #7 at [168, 345]: 2 cells, 0.366 cm³ deficit, no 3x3, 0 hulls.
- #8 at [171, 346]: 1 cells, 0.265 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3510, 'max_short_mm': 29.5357, 'phantom_cells': 850, 'max_phantom_mm': 85.6333}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.0474, 'phantom_cells': 850, 'max_phantom_mm': 85.6333}.

- #1 at [197, 112]: 3509 cells, 1341.901 cm³ deficit, accepted, 7 hulls.
- #2 at [211, 134]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 33 convex hulls including 18 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
