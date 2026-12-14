# ABO B07QDL488Q: beige wingback armchair with a tufted back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

31 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 27 → 31 (budget 64). Lost through-rays and signed premature hits: 120 → 3. Baseline covered scan area 5.2993447 of 5.3131566 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,43,span,5,5,0,-0.10639907599999995,120,117,keep
coarse1,43,span,4,4,0,-0.10639907599999995,117,107,keep
coarse1,44,span,5,30,2,0.6695968535999998,107,105,keep
coarse1,44,span,8,28,2,0.6695968535999998,105,3,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qbmqh47`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 31 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 15 hulls; skipped 0 without a hit and 21 with d>80 mm. Before {'missing': 0, 'short_cells': 1390, 'max_short_mm': 143.8699, 'phantom_cells': 47, 'max_phantom_mm': 51.6767}; after {'missing': 0, 'short_cells': 34, 'max_short_mm': 143.8699, 'phantom_cells': 47, 'max_phantom_mm': 51.6767}.

- #1 at [44, 15]: 549 cells, 314.509 cm³ deficit, accepted, 10 hulls.
- #2 at [53, 120]: 211 cells, 36.172 cm³ deficit, accepted, 1 hulls.
- #3 at [63, 75]: 60 cells, 6.096 cm³ deficit, accepted, 1 hulls.
- #4 at [125, 14]: 5 cells, 1.046 cm³ deficit, no 3x3, 0 hulls.
- #5 at [140, 13]: 2 cells, 0.274 cm³ deficit, no 3x3, 0 hulls.
- #6 at [143, 11]: 17 cells, 4.374 cm³ deficit, accepted, 2 hulls.
- #7 at [145, 19]: 519 cells, 92.970 cm³ deficit, accepted, 1 hulls.
- #8 at [147, 139]: 4 cells, 4.366 cm³ deficit, no 3x3, 0 hulls.
- #9 at [149, 136]: 2 cells, 0.994 cm³ deficit, no 3x3, 0 hulls.
back: 6/18 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 813, 'max_short_mm': 11.5235, 'phantom_cells': 3334, 'max_phantom_mm': 25.8724}; after {'missing': 0, 'short_cells': 129, 'max_short_mm': 11.5235, 'phantom_cells': 3334, 'max_phantom_mm': 25.8724}.

- #1 at [20, 106]: 11 cells, 1.391 cm³ deficit, no 3x3, 0 hulls.
- #2 at [20, 130]: 142 cells, 25.207 cm³ deficit, accepted, 1 hulls.
- #3 at [20, 160]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #4 at [22, 178]: 6 cells, 0.775 cm³ deficit, no 3x3, 0 hulls.
- #5 at [28, 180]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #6 at [34, 138]: 29 cells, 3.276 cm³ deficit, accepted, 1 hulls.
- #7 at [43, 152]: 169 cells, 28.214 cm³ deficit, accepted, 1 hulls.
- #8 at [45, 178]: 19 cells, 2.660 cm³ deficit, no 3x3, 0 hulls.
- #9 at [49, 176]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #10 at [64, 178]: 29 cells, 4.444 cm³ deficit, no 3x3, 0 hulls.
- #11 at [66, 154]: 129 cells, 19.770 cm³ deficit, accepted, 1 hulls.
- #12 at [83, 178]: 41 cells, 7.249 cm³ deficit, no 3x3, 0 hulls.
- #13 at [88, 156]: 85 cells, 11.890 cm³ deficit, accepted, 1 hulls.
- #14 at [109, 163]: 130 cells, 18.288 cm³ deficit, accepted, 1 hulls.
- #15 at [116, 180]: 2 cells, 0.404 cm³ deficit, no 3x3, 0 hulls.
- #16 at [119, 179]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #17 at [121, 138]: 16 cells, 2.429 cm³ deficit, no 3x3, 0 hulls.
- #18 at [121, 160]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 52 convex hulls including 21 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
