# ABO B075X4VMC5: amazon brand – rivet lawson modern angled sofa, pearl

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 42 → 1. Baseline covered scan area 9.8903894 of 9.8903902 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,101,1,27,27,1,0.0,42,3,keep
depth+z,11899,early,27,48,1,-0.7650032386770832,7280,3967,keep
depth+z,89547,early,29,49,1,0.7691721936562499,3558,383,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 617.94 cm² (3.771%), +z early 590.53 cm² (3.604%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b075x4pt3t`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 51 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/22 patches, 6 hulls; skipped 103 without a hit and 589 with d>80 mm. Before {'missing': 103, 'short_cells': 29172, 'max_short_mm': 174.2725, 'phantom_cells': 433, 'max_phantom_mm': 235.6111}; after {'missing': 103, 'short_cells': 28905, 'max_short_mm': 174.2725, 'phantom_cells': 433, 'max_phantom_mm': 235.6111}.

- #1 at [50, 32]: 2 cells, 0.259 cm³ deficit, no 3x3, 0 hulls.
- #2 at [57, 238]: 56 cells, 93.500 cm³ deficit, no 3x3, 0 hulls.
- #3 at [57, 336]: 67 cells, 20.630 cm³ deficit, accepted, 2 hulls.
- #4 at [59, 29]: 13 cells, 1.491 cm³ deficit, no 3x3, 0 hulls.
- #5 at [60, 51]: 17 cells, 2.598 cm³ deficit, no 3x3, 0 hulls.
- #6 at [61, 40]: 2 cells, 0.350 cm³ deficit, no 3x3, 0 hulls.
- #7 at [61, 359]: 2 cells, 0.416 cm³ deficit, no 3x3, 0 hulls.
- #8 at [62, 39]: 1 cells, 0.230 cm³ deficit, no 3x3, 0 hulls.
- #9 at [62, 38]: 28173 cells, 6585.715 cm³ deficit, budget, 0 hulls.
- #10 at [62, 197]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #11 at [62, 208]: 21 cells, 2.398 cm³ deficit, no 3x3, 0 hulls.
- #12 at [62, 338]: 38 cells, 4.460 cm³ deficit, accepted, 1 hulls.
- #13 at [63, 198]: 1 cells, 0.246 cm³ deficit, no 3x3, 0 hulls.
- #14 at [64, 37]: 4 cells, 0.837 cm³ deficit, no 3x3, 0 hulls.
- #15 at [64, 172]: 38 cells, 4.279 cm³ deficit, accepted, 1 hulls.
- #16 at [66, 369]: 56 cells, 18.493 cm³ deficit, accepted, 1 hulls.
- #17 at [70, 30]: 68 cells, 16.864 cm³ deficit, accepted, 1 hulls.
- #18 at [77, 344]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #19 at [94, 368]: 8 cells, 4.721 cm³ deficit, no 3x3, 0 hulls.
- #20 at [164, 43]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #21 at [164, 357]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #22 at [167, 268]: 12 cells, 19.271 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 10723, 'max_short_mm': 36.3061, 'phantom_cells': 181, 'max_phantom_mm': 20.9924}; after {'missing': 0, 'short_cells': 3, 'max_short_mm': 4.8687, 'phantom_cells': 181, 'max_phantom_mm': 20.9924}.

- #1 at [25, 162]: 3 cells, 0.335 cm³ deficit, no 3x3, 0 hulls.
- #2 at [41, 139]: 4968 cells, 2341.164 cm³ deficit, accepted, 1 hulls.
- #3 at [199, 139]: 5457 cells, 1578.480 cm³ deficit, accepted, 3 hulls.
- #4 at [350, 136]: 295 cells, 46.901 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 62 convex hulls including 11 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
