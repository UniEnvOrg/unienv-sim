# ABO B07VNL9RHD: amazon brand - movian lina - poltrona, grigio antracite, gambe nere in legno

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 36 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 12 → 12. Baseline covered scan area 3.6300488 of 3.6300689 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vnl9t6d`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 6/9 patches, 14 hulls; skipped 1 without a hit and 5 with d>80 mm. Before {'missing': 1, 'short_cells': 6001, 'max_short_mm': 151.2051, 'phantom_cells': 620, 'max_phantom_mm': 94.2603}; after {'missing': 1, 'short_cells': 34, 'max_short_mm': 151.2051, 'phantom_cells': 620, 'max_phantom_mm': 94.2603}.

- #1 at [60, 61]: 21 cells, 2.645 cm³ deficit, no 3x3, 0 hulls.
- #2 at [61, 26]: 2150 cells, 327.782 cm³ deficit, accepted, 5 hulls.
- #3 at [61, 99]: 931 cells, 145.925 cm³ deficit, accepted, 1 hulls.
- #4 at [76, 129]: 95 cells, 18.700 cm³ deficit, accepted, 3 hulls.
- #5 at [103, 80]: 13 cells, 1.321 cm³ deficit, accepted, 1 hulls.
- #6 at [104, 99]: 1262 cells, 207.388 cm³ deficit, accepted, 3 hulls.
- #7 at [115, 37]: 1516 cells, 240.965 cm³ deficit, accepted, 1 hulls.
- #8 at [157, 27]: 4 cells, 0.452 cm³ deficit, no 3x3, 0 hulls.
- #9 at [158, 31]: 4 cells, 0.935 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 2 hulls; skipped 0 without a hit and 4 with d>80 mm. Before {'missing': 0, 'short_cells': 308, 'max_short_mm': 124.4218, 'phantom_cells': 2969, 'max_phantom_mm': 57.8679}; after {'missing': 0, 'short_cells': 46, 'max_short_mm': 6.1468, 'phantom_cells': 2969, 'max_phantom_mm': 57.8679}.

- #1 at [14, 144]: 109 cells, 17.848 cm³ deficit, accepted, 1 hulls.
- #2 at [43, 157]: 5 cells, 0.612 cm³ deficit, no 3x3, 0 hulls.
- #3 at [51, 158]: 5 cells, 0.611 cm³ deficit, no 3x3, 0 hulls.
- #4 at [100, 148]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [110, 154]: 35 cells, 4.234 cm³ deficit, no 3x3, 0 hulls.
- #6 at [140, 136]: 149 cells, 46.680 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
