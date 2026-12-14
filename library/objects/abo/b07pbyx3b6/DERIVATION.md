# ABO B07PBYX3B6: amazon brand – rivet andrews contemporary sofa couch with removable cushions, wathet blue

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 15.4649612 of 15.4662387 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p8sthzg`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/27 patches, 12 hulls; skipped 3 without a hit and 42 with d>80 mm. Before {'missing': 3, 'short_cells': 25046, 'max_short_mm': 339.6609, 'phantom_cells': 0, 'max_phantom_mm': 3.1639}; after {'missing': 3, 'short_cells': 93, 'max_short_mm': 339.6609, 'phantom_cells': 15, 'max_phantom_mm': 6.0129}.

- #1 at [78, 197]: 1 cells, 0.272 cm³ deficit, no 3x3, 0 hulls.
- #2 at [79, 44]: 21072 cells, 5336.837 cm³ deficit, accepted, 10 hulls.
- #3 at [80, 33]: 1466 cells, 271.927 cm³ deficit, accepted, 1 hulls.
- #4 at [80, 221]: 1 cells, 0.114 cm³ deficit, no 3x3, 0 hulls.
- #5 at [81, 42]: 2 cells, 0.308 cm³ deficit, no 3x3, 0 hulls.
- #6 at [81, 222]: 2 cells, 0.302 cm³ deficit, no 3x3, 0 hulls.
- #7 at [90, 159]: 4 cells, 0.480 cm³ deficit, no 3x3, 0 hulls.
- #8 at [148, 51]: 2409 cells, 386.351 cm³ deficit, accepted, 1 hulls.
- #9 at [176, 37]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #10 at [176, 372]: 11 cells, 1.167 cm³ deficit, no 3x3, 0 hulls.
- #11 at [176, 380]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #12 at [177, 209]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #13 at [178, 206]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #14 at [178, 385]: 2 cells, 0.313 cm³ deficit, no 3x3, 0 hulls.
- #15 at [179, 6]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #16 at [179, 30]: 1 cells, 1.482 cm³ deficit, no 3x3, 0 hulls.
- #17 at [179, 41]: 10 cells, 1.181 cm³ deficit, no 3x3, 0 hulls.
- #18 at [180, 7]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #19 at [180, 29]: 1 cells, 1.261 cm³ deficit, no 3x3, 0 hulls.
- #20 at [180, 386]: 1 cells, 0.153 cm³ deficit, no 3x3, 0 hulls.
- #21 at [180, 408]: 1 cells, 0.360 cm³ deficit, no 3x3, 0 hulls.
- #22 at [181, 8]: 2 cells, 3.680 cm³ deficit, no 3x3, 0 hulls.
- #23 at [181, 214]: 3 cells, 0.459 cm³ deficit, no 3x3, 0 hulls.
- #24 at [181, 399]: 2 cells, 0.885 cm³ deficit, no 3x3, 0 hulls.
- #25 at [181, 405]: 1 cells, 1.976 cm³ deficit, no 3x3, 0 hulls.
- #26 at [182, 219]: 3 cells, 0.529 cm³ deficit, no 3x3, 0 hulls.
- #27 at [183, 224]: 3 cells, 0.525 cm³ deficit, no 3x3, 0 hulls.
back: 0/4 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2826, 'max_short_mm': 43.342, 'phantom_cells': 0, 'max_phantom_mm': 1.6267}; after {'missing': 0, 'short_cells': 2826, 'max_short_mm': 43.342, 'phantom_cells': 0, 'max_phantom_mm': 1.6267}.

- #1 at [209, 127]: 12 cells, 10.937 cm³ deficit, no 3x3, 0 hulls.
- #2 at [209, 142]: 4 cells, 4.197 cm³ deficit, no 3x3, 0 hulls.
- #3 at [211, 124]: 2796 cells, 1091.248 cm³ deficit, remaining budget, 0 hulls.
- #4 at [218, 176]: 14 cells, 2.303 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 60 convex hulls including 12 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
