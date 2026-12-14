# ABO B075YP3BFD: amazon brand – rivet malida mid-century modern open back swivel kitchen counter height stool, aqua

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

47 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 46 → 47 (budget 64). Lost through-rays and signed premature hits: 10 → 5. Baseline covered scan area 2.0118245 of 2.0118245 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,154,1,8,8,1,-0.16439288399999996,10,5,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075yq8qkt`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 47 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/10 patches, 4 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 1692, 'max_short_mm': 55.707, 'phantom_cells': 2, 'max_phantom_mm': 4.6312}; after {'missing': 5, 'short_cells': 58, 'max_short_mm': 55.707, 'phantom_cells': 2, 'max_phantom_mm': 4.6312}.

- #1 at [28, 33]: 947 cells, 143.601 cm³ deficit, accepted, 1 hulls.
- #2 at [40, 89]: 38 cells, 6.694 cm³ deficit, no 3x3, 0 hulls.
- #3 at [64, 81]: 63 cells, 6.511 cm³ deficit, accepted, 1 hulls.
- #4 at [85, 13]: 76 cells, 8.541 cm³ deficit, accepted, 1 hulls.
- #5 at [90, 11]: 2 cells, 0.262 cm³ deficit, no 3x3, 0 hulls.
- #6 at [90, 97]: 4 cells, 0.820 cm³ deficit, no 3x3, 0 hulls.
- #7 at [96, 98]: 8 cells, 1.086 cm³ deficit, no 3x3, 0 hulls.
- #8 at [99, 27]: 548 cells, 104.850 cm³ deficit, accepted, 1 hulls.
- #9 at [108, 11]: 2 cells, 2.068 cm³ deficit, no 3x3, 0 hulls.
- #10 at [109, 15]: 4 cells, 1.346 cm³ deficit, no 3x3, 0 hulls.
back: 0/10 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 41, 'max_short_mm': 10.2486, 'phantom_cells': 595, 'max_phantom_mm': 42.5268}; after {'missing': 0, 'short_cells': 41, 'max_short_mm': 10.2486, 'phantom_cells': 595, 'max_phantom_mm': 42.5268}.

- #1 at [25, 189]: 2 cells, 0.286 cm³ deficit, no 3x3, 0 hulls.
- #2 at [40, 191]: 4 cells, 0.519 cm³ deficit, no 3x3, 0 hulls.
- #3 at [44, 187]: 7 cells, 0.801 cm³ deficit, no 3x3, 0 hulls.
- #4 at [63, 191]: 5 cells, 0.615 cm³ deficit, no 3x3, 0 hulls.
- #5 at [70, 191]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #6 at [83, 161]: 11 cells, 1.561 cm³ deficit, no 3x3, 0 hulls.
- #7 at [90, 188]: 3 cells, 0.525 cm³ deficit, no 3x3, 0 hulls.
- #8 at [95, 179]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #9 at [95, 183]: 6 cells, 0.968 cm³ deficit, no 3x3, 0 hulls.
- #10 at [96, 178]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 51 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
