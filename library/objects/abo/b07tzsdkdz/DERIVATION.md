# ABO B07TZSDKDZ: cream stool with a button tufted back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 13 → 1. Baseline covered scan area 1.7800217 of 1.7801409 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,133,1,19,19,1,-0.14782590299999998,13,16,no_gain
fine0,134,1,19,19,1,-0.09855060199999999,13,16,no_gain
fine0,135,1,19,19,1,-0.049275300999999994,13,16,no_gain
fine0,136,1,19,19,1,0.0,13,16,no_gain
fine0,137,1,19,19,1,0.04927530099999998,13,16,no_gain
fine0,138,1,19,19,1,0.09855060199999996,13,16,no_gain
fine0,139,1,19,19,1,0.14782590299999998,13,16,no_gain
fine1,135,span,19,19,0,-0.060078909999999985,13,1,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07txpxjmk`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 49 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/8 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3657, 'max_short_mm': 23.5364, 'phantom_cells': 152, 'max_phantom_mm': 55.8399}; after {'missing': 0, 'short_cells': 309, 'max_short_mm': 23.5364, 'phantom_cells': 152, 'max_phantom_mm': 55.8399}.

- #1 at [37, 3]: 295 cells, 53.977 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [38, 94]: 1 cells, 0.173 cm³ deficit, no 3x3, 0 hulls.
- #3 at [39, 95]: 3 cells, 0.451 cm³ deficit, no 3x3, 0 hulls.
- #4 at [40, 91]: 1 cells, 0.127 cm³ deficit, no 3x3, 0 hulls.
- #5 at [48, 2]: 9 cells, 3.138 cm³ deficit, no 3x3, 0 hulls.
- #6 at [48, 39]: 1712 cells, 259.661 cm³ deficit, accepted, 1 hulls.
- #7 at [52, 2]: 1217 cells, 187.253 cm³ deficit, accepted, 1 hulls.
- #8 at [89, 20]: 419 cells, 46.574 cm³ deficit, accepted, 1 hulls.
back: 2/4 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 69, 'max_short_mm': 6.092, 'phantom_cells': 2106, 'max_phantom_mm': 27.7516}; after {'missing': 0, 'short_cells': 18, 'max_short_mm': 5.5589, 'phantom_cells': 2106, 'max_phantom_mm': 27.7516}.

- #1 at [5, 201]: 7 cells, 0.844 cm³ deficit, no 3x3, 0 hulls.
- #2 at [10, 205]: 11 cells, 1.223 cm³ deficit, no 3x3, 0 hulls.
- #3 at [80, 162]: 32 cells, 3.713 cm³ deficit, accepted, 1 hulls.
- #4 at [90, 199]: 19 cells, 2.414 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 54 convex hulls including 5 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
