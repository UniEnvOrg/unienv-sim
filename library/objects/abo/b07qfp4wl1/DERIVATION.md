# ABO B07QFP4WL1: amazon brand – ravenna home maplewood rocker recliner, leather, amber

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 7 → 7. Baseline covered scan area 8.4142557 of 8.4142557 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07qcmb9wc`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/15 patches, 4 hulls; skipped 0 without a hit and 2 with d>80 mm. Before {'missing': 0, 'short_cells': 10071, 'max_short_mm': 190.3763, 'phantom_cells': 40, 'max_phantom_mm': 16.7698}; after {'missing': 0, 'short_cells': 9151, 'max_short_mm': 190.3763, 'phantom_cells': 40, 'max_phantom_mm': 16.7698}.

- #1 at [61, 37]: 31 cells, 7.820 cm³ deficit, accepted, 1 hulls.
- #2 at [62, 161]: 2 cells, 2.294 cm³ deficit, no 3x3, 0 hulls.
- #3 at [63, 159]: 1 cells, 0.108 cm³ deficit, no 3x3, 0 hulls.
- #4 at [64, 154]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.
- #5 at [66, 157]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #6 at [67, 63]: 782 cells, 149.769 cm³ deficit, accepted, 1 hulls.
- #7 at [68, 156]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #8 at [72, 5]: 4680 cells, 1103.744 cm³ deficit, no feasible cut, 0 hulls.
- #9 at [73, 146]: 4393 cells, 1112.372 cm³ deficit, no feasible cut, 0 hulls.
- #10 at [74, 46]: 88 cells, 19.212 cm³ deficit, accepted, 1 hulls.
- #11 at [74, 147]: 19 cells, 4.349 cm³ deficit, accepted, 1 hulls.
- #12 at [81, 194]: 1 cells, 0.128 cm³ deficit, no 3x3, 0 hulls.
- #13 at [84, 193]: 22 cells, 2.844 cm³ deficit, no 3x3, 0 hulls.
- #14 at [85, 97]: 31 cells, 8.418 cm³ deficit, no 3x3, 0 hulls.
- #15 at [190, 5]: 15 cells, 2.722 cm³ deficit, no 3x3, 0 hulls.
back: 1/6 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1528, 'max_short_mm': 31.8939, 'phantom_cells': 8, 'max_phantom_mm': 7.0658}; after {'missing': 0, 'short_cells': 9, 'max_short_mm': 26.7612, 'phantom_cells': 8, 'max_phantom_mm': 7.0658}.

- #1 at [43, 211]: 2 cells, 0.405 cm³ deficit, no 3x3, 0 hulls.
- #2 at [45, 181]: 2 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #3 at [45, 183]: 1519 cells, 387.211 cm³ deficit, accepted, 6 hulls.
- #4 at [152, 186]: 2 cells, 0.207 cm³ deficit, no 3x3, 0 hulls.
- #5 at [153, 212]: 2 cells, 0.789 cm³ deficit, no 3x3, 0 hulls.
- #6 at [155, 211]: 1 cells, 0.669 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 58 convex hulls including 10 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel. Fixed furniture in the scanned configuration only; no articulated motion. Title width 39 inches matches the length field; listing dimensions correspond to W/D/H in L/H/W order.
