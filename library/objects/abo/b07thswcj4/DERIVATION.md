# ABO B07THSWCJ4: white shell chair with white legs

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 16 → 10. Baseline covered scan area 1.5389125 of 1.5398579 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,161,1,43,43,1,-0.14549997599999998,16,13,keep
depth+z,5138,early,5,5,1,-0.09342211573770487,1457,1116,keep
depth-y,26506,early,1,1,2,0.7681924973004693,435,182,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 161.61 cm² (7.248%), -y early 67.44 cm² (6.481%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b07tc2mbrl`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 51 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/12 patches, 2 hulls; skipped 18 without a hit and 1 with d>80 mm. Before {'missing': 18, 'short_cells': 502, 'max_short_mm': 394.9651, 'phantom_cells': 1390, 'max_phantom_mm': 203.2898}; after {'missing': 18, 'short_cells': 25, 'max_short_mm': 394.9651, 'phantom_cells': 1390, 'max_phantom_mm': 203.2898}.

- #1 at [27, 23]: 65 cells, 12.553 cm³ deficit, accepted, 1 hulls.
- #2 at [42, 8]: 9 cells, 1.331 cm³ deficit, no 3x3, 0 hulls.
- #3 at [86, 8]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #4 at [88, 9]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
- #5 at [89, 10]: 412 cells, 53.143 cm³ deficit, accepted, 1 hulls.
- #6 at [93, 64]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #7 at [97, 85]: 1 cells, 0.153 cm³ deficit, no 3x3, 0 hulls.
- #8 at [103, 75]: 1 cells, 0.164 cm³ deficit, no 3x3, 0 hulls.
- #9 at [104, 72]: 2 cells, 0.269 cm³ deficit, no 3x3, 0 hulls.
- #10 at [105, 69]: 2 cells, 0.258 cm³ deficit, no 3x3, 0 hulls.
- #11 at [106, 66]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #12 at [109, 49]: 5 cells, 0.527 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 229, 'max_short_mm': 7.8875, 'phantom_cells': 1764, 'max_phantom_mm': 50.8767}; after {'missing': 0, 'short_cells': 8, 'max_short_mm': 5.1171, 'phantom_cells': 1764, 'max_phantom_mm': 50.8767}.

- #1 at [19, 158]: 56 cells, 6.721 cm³ deficit, accepted, 1 hulls.
- #2 at [41, 143]: 8 cells, 0.941 cm³ deficit, no 3x3, 0 hulls.
- #3 at [72, 142]: 165 cells, 24.321 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 55 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
