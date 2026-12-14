# ABO B082MSJRDP: grey tufted wingback armchair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 40 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 73 → 19. Baseline covered scan area 4.0675738 of 4.0675738 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,185,0,0,0,0,0.0,73,45,keep
fine1,178,1,15,14,2,0.5973419204999999,45,43,keep
fine1,178,1,16,51,0,0.0,43,19,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b082ms2r6p`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 51 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/19 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5403, 'max_short_mm': 61.6714, 'phantom_cells': 1812, 'max_phantom_mm': 77.5614}; after {'missing': 0, 'short_cells': 3342, 'max_short_mm': 61.6714, 'phantom_cells': 1812, 'max_phantom_mm': 77.5614}.

- #1 at [50, 31]: 3154 cells, 516.626 cm³ deficit, remaining budget, 0 hulls.
- #2 at [51, 41]: 1 cells, 0.713 cm³ deficit, no 3x3, 0 hulls.
- #3 at [53, 118]: 1 cells, 1.073 cm³ deficit, no 3x3, 0 hulls.
- #4 at [71, 123]: 2 cells, 0.276 cm³ deficit, no 3x3, 0 hulls.
- #5 at [73, 124]: 2 cells, 0.315 cm³ deficit, no 3x3, 0 hulls.
- #6 at [76, 30]: 2 cells, 0.801 cm³ deficit, no 3x3, 0 hulls.
- #7 at [76, 125]: 2 cells, 0.344 cm³ deficit, no 3x3, 0 hulls.
- #8 at [81, 126]: 1 cells, 0.193 cm³ deficit, no 3x3, 0 hulls.
- #9 at [82, 29]: 1 cells, 0.155 cm³ deficit, no 3x3, 0 hulls.
- #10 at [90, 50]: 287 cells, 31.068 cm³ deficit, accepted, 1 hulls.
- #11 at [124, 46]: 1682 cells, 233.552 cm³ deficit, accepted, 1 hulls.
- #12 at [160, 5]: 8 cells, 0.950 cm³ deficit, no 3x3, 0 hulls.
- #13 at [160, 145]: 58 cells, 9.851 cm³ deficit, accepted, 1 hulls.
- #14 at [168, 10]: 34 cells, 3.941 cm³ deficit, accepted, 1 hulls.
- #15 at [170, 5]: 10 cells, 2.050 cm³ deficit, no 3x3, 0 hulls.
- #16 at [171, 75]: 10 cells, 1.022 cm³ deficit, no 3x3, 0 hulls.
- #17 at [172, 139]: 11 cells, 1.155 cm³ deficit, no 3x3, 0 hulls.
- #18 at [176, 15]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #19 at [177, 16]: 136 cells, 30.643 cm³ deficit, no 3x3, 0 hulls.
back: 3/11 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 344, 'max_short_mm': 25.2612, 'phantom_cells': 3300, 'max_phantom_mm': 86.8095}; after {'missing': 0, 'short_cells': 59, 'max_short_mm': 10.2083, 'phantom_cells': 3310, 'max_phantom_mm': 86.8095}.

- #1 at [21, 164]: 19 cells, 2.717 cm³ deficit, no 3x3, 0 hulls.
- #2 at [40, 114]: 118 cells, 35.306 cm³ deficit, accepted, 2 hulls.
- #3 at [44, 160]: 20 cells, 3.420 cm³ deficit, no 3x3, 0 hulls.
- #4 at [57, 98]: 122 cells, 28.010 cm³ deficit, accepted, 1 hulls.
- #5 at [57, 174]: 8 cells, 0.911 cm³ deficit, no 3x3, 0 hulls.
- #6 at [67, 164]: 45 cells, 6.553 cm³ deficit, accepted, 1 hulls.
- #7 at [68, 179]: 4 cells, 0.758 cm³ deficit, no 3x3, 0 hulls.
- #8 at [94, 98]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #9 at [94, 169]: 2 cells, 0.214 cm³ deficit, no 3x3, 0 hulls.
- #10 at [107, 114]: 4 cells, 0.421 cm³ deficit, no 3x3, 0 hulls.
- #11 at [118, 125]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 59 convex hulls including 8 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
