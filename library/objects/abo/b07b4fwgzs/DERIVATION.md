# ABO B07B4FWGZS: amazon brand – stone & beam andover sofa couch, saddle-colored leather

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

23 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 23 → 23 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 19.9845040 of 19.9845040 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07b4m4hbs`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 23 unchanged existing pieces + 27 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/13 patches, 27 hulls; skipped 13 without a hit and 118 with d>80 mm. Before {'missing': 13, 'short_cells': 36259, 'max_short_mm': 329.9378, 'phantom_cells': 0, 'max_phantom_mm': 0.2585}; after {'missing': 11, 'short_cells': 130, 'max_short_mm': 244.0239, 'phantom_cells': 0, 'max_phantom_mm': 3.9463}.

- #1 at [123, 3]: 476 cells, 146.617 cm³ deficit, accepted, 1 hulls.
- #2 at [123, 3]: 35651 cells, 7739.176 cm³ deficit, accepted, 26 hulls.
- #3 at [172, 143]: 1 cells, 0.354 cm³ deficit, no 3x3, 0 hulls.
- #4 at [173, 141]: 2 cells, 3.425 cm³ deficit, no 3x3, 0 hulls.
- #5 at [173, 145]: 1 cells, 1.647 cm³ deficit, no 3x3, 0 hulls.
- #6 at [174, 143]: 1 cells, 1.316 cm³ deficit, no 3x3, 0 hulls.
- #7 at [177, 8]: 1 cells, 0.477 cm³ deficit, no 3x3, 0 hulls.
- #8 at [179, 13]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #9 at [180, 11]: 2 cells, 0.207 cm³ deficit, no 3x3, 0 hulls.
- #10 at [316, 142]: 2 cells, 2.342 cm³ deficit, no 3x3, 0 hulls.
- #11 at [327, 11]: 1 cells, 0.921 cm³ deficit, no 3x3, 0 hulls.
- #12 at [328, 9]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #13 at [329, 8]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 50 convex hulls including 27 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The 2286 mm listing width matches the span across the feet (2291 mm); the outside arms measure 2464 mm. Native scan dimensions retained.
