# ABO B07TWLVLCY: navy chair with an open back and low arms

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 15 → 27 (budget 64). Lost through-rays and signed premature hits: 180 → 33. Baseline covered scan area 1.6295433 of 1.6295433 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,45,span,2,2,2,0.6074576423999999,180,145,keep
coarse1,27,span,2,15,0,-0.20698304199999998,145,144,keep
fine0,147,1,3,18,1,-0.16773851999999995,144,137,keep
fine0,148,0,4,20,1,-0.11182567999999998,137,126,keep
fine0,196,1,6,16,1,-0.16773851999999995,126,113,keep
fine0,150,0,5,22,1,0.0,113,97,keep
fine0,197,1,8,24,1,-0.11182567999999998,97,84,keep
fine0,199,1,9,28,1,0.0,84,67,keep
fine0,151,0,6,26,1,0.05591283999999997,67,58,keep
fine0,152,0,7,32,2,0.4640301434999998,58,54,keep
fine0,153,1,8,34,1,0.16773851999999995,54,44,keep
fine0,201,1,13,30,1,0.11182567999999994,44,33,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075ymy27c`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 27 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/12 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1862, 'max_short_mm': 24.4932, 'phantom_cells': 156, 'max_phantom_mm': 194.3869}; after {'missing': 0, 'short_cells': 100, 'max_short_mm': 24.4932, 'phantom_cells': 156, 'max_phantom_mm': 194.3869}.

- #1 at [30, 47]: 228 cells, 26.785 cm³ deficit, accepted, 1 hulls.
- #2 at [32, 25]: 2 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.
- #3 at [39, 17]: 81 cells, 18.753 cm³ deficit, accepted, 1 hulls.
- #4 at [43, 87]: 76 cells, 13.825 cm³ deficit, no 3x3, 0 hulls.
- #5 at [71, 27]: 496 cells, 54.866 cm³ deficit, accepted, 1 hulls.
- #6 at [74, 65]: 359 cells, 39.689 cm³ deficit, accepted, 1 hulls.
- #7 at [83, 95]: 3 cells, 0.398 cm³ deficit, no 3x3, 0 hulls.
- #8 at [88, 96]: 2 cells, 0.236 cm³ deficit, no 3x3, 0 hulls.
- #9 at [91, 97]: 39 cells, 8.541 cm³ deficit, accepted, 2 hulls.
- #10 at [93, 11]: 11 cells, 2.903 cm³ deficit, no 3x3, 0 hulls.
- #11 at [103, 14]: 559 cells, 103.467 cm³ deficit, accepted, 1 hulls.
- #12 at [105, 10]: 6 cells, 2.032 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 2 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 275, 'max_short_mm': 14.6996, 'phantom_cells': 1067, 'max_phantom_mm': 36.2655}; after {'missing': 1, 'short_cells': 79, 'max_short_mm': 9.6608, 'phantom_cells': 1067, 'max_phantom_mm': 36.2655}.

- #1 at [10, 150]: 97 cells, 21.685 cm³ deficit, accepted, 1 hulls.
- #2 at [22, 146]: 7 cells, 0.742 cm³ deficit, no 3x3, 0 hulls.
- #3 at [56, 137]: 30 cells, 3.447 cm³ deficit, no 3x3, 0 hulls.
- #4 at [78, 135]: 42 cells, 6.913 cm³ deficit, no 3x3, 0 hulls.
- #5 at [90, 149]: 99 cells, 18.199 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 36 convex hulls including 9 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
