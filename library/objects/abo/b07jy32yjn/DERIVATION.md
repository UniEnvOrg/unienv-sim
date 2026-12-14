# ABO B07JY32YJN: amazon brand – stone & beam wolcott swivel chair, fabric, mist

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 124 → 11. Baseline covered scan area 4.5756317 of 4.5783878 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,44,span,47,47,0,-0.06457846849999999,124,83,keep
fine0,161,1,48,49,1,-0.25927584899999995,83,65,keep
fine0,182,1,47,48,1,-0.25927584899999995,65,33,keep
coarse1,44,span,4,4,0,-0.06457846849999999,33,28,keep
coarse1,44,span,14,13,0,-0.06457846849999999,28,18,keep
fine0,147,1,48,46,1,-0.25927584899999995,18,11,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07jy32yhk`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 54 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/17 patches, 9 hulls; skipped 1 without a hit and 7 with d>80 mm. Before {'missing': 1, 'short_cells': 4444, 'max_short_mm': 105.9994, 'phantom_cells': 879, 'max_phantom_mm': 91.8256}; after {'missing': 1, 'short_cells': 1070, 'max_short_mm': 105.9994, 'phantom_cells': 879, 'max_phantom_mm': 91.8256}.

- #1 at [66, 66]: 434 cells, 74.535 cm³ deficit, accepted, 6 hulls.
- #2 at [74, 27]: 464 cells, 75.717 cm³ deficit, remaining budget, 0 hulls.
- #3 at [106, 56]: 955 cells, 133.677 cm³ deficit, accepted, 1 hulls.
- #4 at [109, 138]: 2 cells, 0.287 cm³ deficit, no 3x3, 0 hulls.
- #5 at [113, 139]: 35 cells, 6.388 cm³ deficit, no 3x3, 0 hulls.
- #6 at [115, 126]: 169 cells, 23.329 cm³ deficit, remaining budget, 0 hulls.
- #7 at [117, 40]: 77 cells, 9.139 cm³ deficit, remaining budget, 0 hulls.
- #8 at [137, 144]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #9 at [139, 145]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #10 at [140, 26]: 1 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #11 at [143, 36]: 1779 cells, 262.563 cm³ deficit, accepted, 1 hulls.
- #12 at [153, 147]: 206 cells, 37.790 cm³ deficit, accepted, 1 hulls.
- #13 at [154, 10]: 4 cells, 1.290 cm³ deficit, no 3x3, 0 hulls.
- #14 at [155, 13]: 74 cells, 8.295 cm³ deficit, remaining budget, 0 hulls.
- #15 at [170, 138]: 25 cells, 2.568 cm³ deficit, remaining budget, 0 hulls.
- #16 at [176, 29]: 209 cells, 24.142 cm³ deficit, remaining budget, 0 hulls.
- #17 at [181, 157]: 1 cells, 0.168 cm³ deficit, no 3x3, 0 hulls.
back: 1/6 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 310, 'max_short_mm': 16.2441, 'phantom_cells': 4484, 'max_phantom_mm': 41.5004}; after {'missing': 0, 'short_cells': 136, 'max_short_mm': 15.0924, 'phantom_cells': 4484, 'max_phantom_mm': 41.5004}.

- #1 at [9, 144]: 18 cells, 2.146 cm³ deficit, remaining budget, 0 hulls.
- #2 at [9, 157]: 76 cells, 9.661 cm³ deficit, remaining budget, 0 hulls.
- #3 at [19, 141]: 21 cells, 2.552 cm³ deficit, remaining budget, 0 hulls.
- #4 at [59, 165]: 15 cells, 2.567 cm³ deficit, no 3x3, 0 hulls.
- #5 at [131, 155]: 174 cells, 38.332 cm³ deficit, accepted, 1 hulls.
- #6 at [160, 162]: 6 cells, 1.317 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
