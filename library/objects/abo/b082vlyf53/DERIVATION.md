# ABO B082VLYF53: tan leather armless chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 40 → 44 (budget 64). Lost through-rays and signed premature hits: 74 → 12. Baseline covered scan area 2.4063419 of 2.4437707 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,42,span,11,11,2,0.6547103135999998,74,49,keep
fine0,127,1,11,40,1,-0.14020797599999998,49,34,keep
fine0,127,1,12,43,1,-0.14020797599999998,34,,degenerate
fine0,128,1,12,43,1,-0.07010398799999999,34,28,keep
fine0,129,1,13,45,2,0.43192694299999984,28,12,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b082vkxxn2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 44 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/8 patches, 1 hulls; skipped 7 without a hit and 0 with d>80 mm. Before {'missing': 7, 'short_cells': 3809, 'max_short_mm': 23.3198, 'phantom_cells': 2396, 'max_phantom_mm': 202.0949}; after {'missing': 7, 'short_cells': 155, 'max_short_mm': 18.649, 'phantom_cells': 2396, 'max_phantom_mm': 202.0949}.

- #1 at [69, 24]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #2 at [69, 116]: 68 cells, 13.956 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 17]: 41 cells, 8.100 cm³ deficit, no 3x3, 0 hulls.
- #4 at [94, 14]: 21 cells, 4.977 cm³ deficit, no 3x3, 0 hulls.
- #5 at [107, 136]: 9 cells, 1.114 cm³ deficit, no 3x3, 0 hulls.
- #6 at [130, 7]: 3656 cells, 660.146 cm³ deficit, accepted, 1 hulls.
- #7 at [158, 3]: 12 cells, 1.439 cm³ deficit, no 3x3, 0 hulls.
- #8 at [167, 5]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
back: 0/8 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 85, 'max_short_mm': 8.9633, 'phantom_cells': 6492, 'max_phantom_mm': 50.1653}; after {'missing': 0, 'short_cells': 85, 'max_short_mm': 8.9633, 'phantom_cells': 6492, 'max_phantom_mm': 50.1653}.

- #1 at [13, 130]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.
- #2 at [14, 144]: 5 cells, 0.717 cm³ deficit, no 3x3, 0 hulls.
- #3 at [15, 152]: 7 cells, 1.030 cm³ deficit, no 3x3, 0 hulls.
- #4 at [16, 162]: 10 cells, 1.485 cm³ deficit, no 3x3, 0 hulls.
- #5 at [17, 129]: 13 cells, 1.807 cm³ deficit, no 3x3, 0 hulls.
- #6 at [17, 172]: 7 cells, 1.108 cm³ deficit, no 3x3, 0 hulls.
- #7 at [56, 97]: 41 cells, 5.846 cm³ deficit, no 3x3, 0 hulls.
- #8 at [123, 174]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 45 convex hulls including 1 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
