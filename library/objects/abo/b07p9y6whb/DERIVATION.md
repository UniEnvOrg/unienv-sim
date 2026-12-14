# ABO B07P9Y6WHB: amazon brand – rivet aiden mid-century leather sofa with tapered wood legs, dark brown

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

14 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 13 → 14 (budget 64). Lost through-rays and signed premature hits: 9 → 3. Baseline covered scan area 12.0213225 of 12.0213225 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,140,1,0,0,1,-0.6630008759999998,9,3,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07bkjxrtq`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 14 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/6 patches, 3 hulls; skipped 0 without a hit and 1 with d>80 mm. Before {'missing': 0, 'short_cells': 101, 'max_short_mm': 109.471, 'phantom_cells': 15583, 'max_phantom_mm': 18.7097}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 109.471, 'phantom_cells': 15583, 'max_phantom_mm': 18.7097}.

- #1 at [99, 73]: 19 cells, 1.996 cm³ deficit, accepted, 1 hulls.
- #2 at [99, 104]: 28 cells, 3.013 cm³ deficit, accepted, 1 hulls.
- #3 at [101, 139]: 3 cells, 0.309 cm³ deficit, no 3x3, 0 hulls.
- #4 at [128, 103]: 43 cells, 4.597 cm³ deficit, accepted, 1 hulls.
- #5 at [131, 139]: 3 cells, 0.307 cm³ deficit, no 3x3, 0 hulls.
- #6 at [178, 411]: 4 cells, 5.046 cm³ deficit, no 3x3, 0 hulls.
back: 1/9 patches, 9 hulls; skipped 38 without a hit and 12 with d>80 mm. Before {'missing': 38, 'short_cells': 9637, 'max_short_mm': 151.819, 'phantom_cells': 1, 'max_phantom_mm': 5.4233}; after {'missing': 38, 'short_cells': 95, 'max_short_mm': 151.819, 'phantom_cells': 1, 'max_phantom_mm': 5.4233}.

- #1 at [28, 91]: 9542 cells, 2382.391 cm³ deficit, accepted, 9 hulls.
- #2 at [31, 148]: 1 cells, 0.698 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 151]: 5 cells, 0.733 cm³ deficit, no 3x3, 0 hulls.
- #4 at [78, 151]: 6 cells, 0.678 cm³ deficit, no 3x3, 0 hulls.
- #5 at [87, 151]: 21 cells, 6.240 cm³ deficit, no 3x3, 0 hulls.
- #6 at [284, 151]: 17 cells, 2.929 cm³ deficit, no 3x3, 0 hulls.
- #7 at [327, 151]: 19 cells, 3.554 cm³ deficit, no 3x3, 0 hulls.
- #8 at [383, 151]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #9 at [413, 105]: 13 cells, 9.273 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 26 convex hulls including 12 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
