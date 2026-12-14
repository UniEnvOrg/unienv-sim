# ABO B075YPTG2Q: teal channel stitched stool with a thin metal frame

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 9 → 9. Baseline covered scan area 0.8953575 of 0.8957816 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-y,21893,early,10,10,2,0.6671960001063828,239,95,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -y early 36.63 cm² (6.061%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b075yp394b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 49 unchanged existing pieces + 1 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/6 patches, 1 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 247, 'max_short_mm': 34.9889, 'phantom_cells': 304, 'max_phantom_mm': 34.9363}; after {'missing': 2, 'short_cells': 113, 'max_short_mm': 34.9889, 'phantom_cells': 304, 'max_phantom_mm': 34.9363}.

- #1 at [27, 79]: 1 cells, 0.172 cm³ deficit, no 3x3, 0 hulls.
- #2 at [28, 85]: 17 cells, 5.593 cm³ deficit, no 3x3, 0 hulls.
- #3 at [41, 11]: 6 cells, 0.933 cm³ deficit, no 3x3, 0 hulls.
- #4 at [44, 85]: 30 cells, 4.704 cm³ deficit, no 3x3, 0 hulls.
- #5 at [50, 10]: 134 cells, 25.653 cm³ deficit, accepted, 1 hulls.
- #6 at [62, 85]: 59 cells, 10.733 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 13, 'max_short_mm': 5.6668, 'phantom_cells': 283, 'max_phantom_mm': 9.1855}; after {'missing': 5, 'short_cells': 13, 'max_short_mm': 5.6668, 'phantom_cells': 283, 'max_phantom_mm': 9.1855}.

- #1 at [12, 182]: 5 cells, 0.609 cm³ deficit, no 3x3, 0 hulls.
- #2 at [27, 186]: 5 cells, 0.609 cm³ deficit, no 3x3, 0 hulls.
- #3 at [84, 182]: 3 cells, 0.383 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 50 convex hulls including 1 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
