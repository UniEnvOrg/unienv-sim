# ABO B07VN6V8F5: amazonbasics - canapé convertible 3 places, gris foncé

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

8 bounded convex pieces. Connected components subdivided by 1 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 7 → 8 (budget 64). Lost through-rays and signed premature hits: 9 → 2. Baseline covered scan area 7.2535222 of 7.2543566 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,91,0,0,0,1,-0.5459999099999999,9,2,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vn7936w`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 8 unchanged existing pieces + 24 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 13/18 patches, 15 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 12265, 'max_short_mm': 56.4038, 'phantom_cells': 3647, 'max_phantom_mm': 111.9757}; after {'missing': 0, 'short_cells': 1116, 'max_short_mm': 11.1197, 'phantom_cells': 3856, 'max_phantom_mm': 111.9757}.

- #1 at [65, 2]: 1477 cells, 385.210 cm³ deficit, accepted, 2 hulls.
- #2 at [65, 9]: 46 cells, 9.919 cm³ deficit, no 3x3, 0 hulls.
- #3 at [65, 195]: 1035 cells, 144.522 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [65, 306]: 3373 cells, 650.064 cm³ deficit, accepted, 2 hulls.
- #5 at [67, 205]: 508 cells, 58.182 cm³ deficit, accepted, 1 hulls.
- #6 at [68, 89]: 419 cells, 48.492 cm³ deficit, accepted, 1 hulls.
- #7 at [73, 129]: 202 cells, 20.954 cm³ deficit, accepted, 1 hulls.
- #8 at [88, 79]: 419 cells, 57.354 cm³ deficit, accepted, 1 hulls.
- #9 at [112, 27]: 3579 cells, 565.791 cm³ deficit, accepted, 1 hulls.
- #10 at [116, 248]: 433 cells, 49.736 cm³ deficit, accepted, 1 hulls.
- #11 at [118, 217]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #12 at [151, 253]: 105 cells, 11.299 cm³ deficit, accepted, 1 hulls.
- #13 at [152, 309]: 26 cells, 2.747 cm³ deficit, no 3x3, 0 hulls.
- #14 at [154, 18]: 161 cells, 20.184 cm³ deficit, accepted, 1 hulls.
- #15 at [154, 64]: 222 cells, 27.543 cm³ deficit, accepted, 1 hulls.
- #16 at [157, 130]: 8 cells, 0.826 cm³ deficit, no 3x3, 0 hulls.
- #17 at [157, 249]: 139 cells, 15.847 cm³ deficit, accepted, 1 hulls.
- #18 at [157, 306]: 112 cells, 13.439 cm³ deficit, accepted, 1 hulls.
back: 5/9 patches, 9 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3999, 'max_short_mm': 55.3795, 'phantom_cells': 633, 'max_phantom_mm': 48.397}; after {'missing': 0, 'short_cells': 92, 'max_short_mm': 55.3795, 'phantom_cells': 633, 'max_phantom_mm': 48.397}.

- #1 at [3, 134]: 6 cells, 1.411 cm³ deficit, no 3x3, 0 hulls.
- #2 at [7, 123]: 1660 cells, 592.069 cm³ deficit, accepted, 3 hulls.
- #3 at [86, 132]: 149 cells, 18.556 cm³ deficit, accepted, 1 hulls.
- #4 at [132, 131]: 69 cells, 7.398 cm³ deficit, accepted, 1 hulls.
- #5 at [192, 124]: 1944 cells, 482.137 cm³ deficit, accepted, 3 hulls.
- #6 at [248, 147]: 85 cells, 12.055 cm³ deficit, accepted, 1 hulls.
- #7 at [304, 149]: 36 cells, 6.445 cm³ deficit, no 3x3, 0 hulls.
- #8 at [355, 139]: 17 cells, 3.153 cm³ deficit, no 3x3, 0 hulls.
- #9 at [359, 116]: 33 cells, 14.778 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 32 convex hulls including 24 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
