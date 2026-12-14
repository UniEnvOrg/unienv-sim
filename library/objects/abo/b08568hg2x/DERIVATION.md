# ABO B08568HG2X: amazon brand – rivet decatur modern faux leather kitchen counter-height stool, black

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 41 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 47 → 49 (budget 64). Lost through-rays and signed premature hits: 42 → 17. Baseline covered scan area 1.4527733 of 1.4527733 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,0,0,16,16,0,-0.16564865099999995,42,21,keep
fine1,2,0,10,10,0,-0.05521621699999999,21,17,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hsjy1jm`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 49 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/16 patches, 8 hulls; skipped 87 without a hit and 0 with d>80 mm. Before {'missing': 87, 'short_cells': 1612, 'max_short_mm': 75.9366, 'phantom_cells': 0, 'max_phantom_mm': 2.2726}; after {'missing': 87, 'short_cells': 63, 'max_short_mm': 33.4805, 'phantom_cells': 0, 'max_phantom_mm': 3.2013}.

- #1 at [28, 75]: 560 cells, 97.436 cm³ deficit, accepted, 1 hulls.
- #2 at [29, 1]: 43 cells, 9.746 cm³ deficit, accepted, 1 hulls.
- #3 at [32, 5]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
- #4 at [33, 8]: 8 cells, 1.105 cm³ deficit, no 3x3, 0 hulls.
- #5 at [34, 17]: 7 cells, 1.346 cm³ deficit, no 3x3, 0 hulls.
- #6 at [34, 68]: 5 cells, 1.121 cm³ deficit, no 3x3, 0 hulls.
- #7 at [34, 77]: 4 cells, 0.409 cm³ deficit, no 3x3, 0 hulls.
- #8 at [35, 29]: 36 cells, 3.980 cm³ deficit, no 3x3, 0 hulls.
- #9 at [46, 3]: 41 cells, 4.925 cm³ deficit, accepted, 1 hulls.
- #10 at [46, 32]: 289 cells, 34.107 cm³ deficit, accepted, 1 hulls.
- #11 at [55, 0]: 2 cells, 1.153 cm³ deficit, no 3x3, 0 hulls.
- #12 at [61, 3]: 59 cells, 6.805 cm³ deficit, accepted, 1 hulls.
- #13 at [73, 0]: 529 cells, 153.044 cm³ deficit, accepted, 1 hulls.
- #14 at [83, 17]: 15 cells, 1.532 cm³ deficit, accepted, 1 hulls.
- #15 at [95, 83]: 11 cells, 1.142 cm³ deficit, accepted, 1 hulls.
- #16 at [97, 6]: 2 cells, 0.201 cm³ deficit, no 3x3, 0 hulls.
back: 2/2 patches, 2 hulls; skipped 8 without a hit and 0 with d>80 mm. Before {'missing': 8, 'short_cells': 2804, 'max_short_mm': 15.5315, 'phantom_cells': 0, 'max_phantom_mm': 0.0773}; after {'missing': 8, 'short_cells': 0, 'max_short_mm': 3.8453, 'phantom_cells': 0, 'max_phantom_mm': 2.0988}.

- #1 at [1, 142]: 99 cells, 17.440 cm³ deficit, accepted, 1 hulls.
- #2 at [1, 142]: 2705 cells, 647.436 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 59 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
