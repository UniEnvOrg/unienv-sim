# ABO B0853VH2YF: amazon brand – stone & beam lessing tufted upholstered glider, hemp

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 209 → 21. Baseline covered scan area 5.4262044 of 5.4483331 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,31,span,5,5,2,0.5721349787999999,209,167,keep
coarse1,31,span,8,7,2,0.5721349787999999,167,21,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0853vfwyx`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 50 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/6 patches, 1 hulls; skipped 37 without a hit and 13 with d>80 mm. Before {'missing': 37, 'short_cells': 9425, 'max_short_mm': 97.1765, 'phantom_cells': 742, 'max_phantom_mm': 171.7834}; after {'missing': 37, 'short_cells': 9410, 'max_short_mm': 97.1765, 'phantom_cells': 742, 'max_phantom_mm': 171.7834}.

- #1 at [60, 23]: 9382 cells, 2089.626 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [95, 18]: 5 cells, 0.600 cm³ deficit, no 3x3, 0 hulls.
- #3 at [95, 146]: 15 cells, 2.481 cm³ deficit, accepted, 1 hulls.
- #4 at [95, 154]: 4 cells, 0.694 cm³ deficit, no 3x3, 0 hulls.
- #5 at [178, 22]: 1 cells, 1.205 cm³ deficit, no 3x3, 0 hulls.
- #6 at [181, 27]: 5 cells, 0.559 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1072, 'max_short_mm': 32.6999, 'phantom_cells': 5156, 'max_phantom_mm': 62.4931}; after {'missing': 0, 'short_cells': 538, 'max_short_mm': 31.3391, 'phantom_cells': 5169, 'max_phantom_mm': 62.4931}.

- #1 at [25, 188]: 11 cells, 1.845 cm³ deficit, no 3x3, 0 hulls.
- #2 at [55, 165]: 472 cells, 154.059 cm³ deficit, accepted, 5 hulls.
- #3 at [62, 135]: 62 cells, 13.729 cm³ deficit, accepted, 1 hulls.
- #4 at [75, 150]: 527 cells, 149.568 cm³ deficit, no feasible cut, 0 hulls.


## Release checks

Final proxy: 57 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel. Fixed furniture in the scanned configuration only; no articulated motion.
