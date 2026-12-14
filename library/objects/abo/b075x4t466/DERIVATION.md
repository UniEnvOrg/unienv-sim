# ABO B075X4T466: brown leather two-seat sofa with studded trim

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 13.5469444 of 13.5929435 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b075x4pt8f`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/17 patches, 1 hulls; skipped 0 without a hit and 95 with d>80 mm. Before {'missing': 0, 'short_cells': 26379, 'max_short_mm': 330.3176, 'phantom_cells': 882, 'max_phantom_mm': 15.3559}; after {'missing': 0, 'short_cells': 26285, 'max_short_mm': 330.3176, 'phantom_cells': 882, 'max_phantom_mm': 15.3559}.

- #1 at [66, 166]: 2 cells, 1.135 cm³ deficit, no 3x3, 0 hulls.
- #2 at [72, 26]: 12625 cells, 2471.427 cm³ deficit, no feasible cut, 0 hulls.
- #3 at [72, 166]: 3 cells, 0.633 cm³ deficit, no 3x3, 0 hulls.
- #4 at [73, 165]: 2 cells, 0.386 cm³ deficit, no 3x3, 0 hulls.
- #5 at [73, 169]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #6 at [74, 162]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #7 at [74, 166]: 13518 cells, 3077.173 cm³ deficit, no feasible cut, 0 hulls.
- #8 at [74, 295]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #9 at [75, 293]: 2 cells, 0.262 cm³ deficit, no 3x3, 0 hulls.
- #10 at [76, 284]: 10 cells, 1.545 cm³ deficit, no 3x3, 0 hulls.
- #11 at [79, 108]: 94 cells, 13.390 cm³ deficit, accepted, 1 hulls.
- #12 at [82, 29]: 1 cells, 0.183 cm³ deficit, no 3x3, 0 hulls.
- #13 at [84, 296]: 1 cells, 0.124 cm³ deficit, no 3x3, 0 hulls.
- #14 at [155, 296]: 4 cells, 0.459 cm³ deficit, no 3x3, 0 hulls.
- #15 at [201, 165]: 4 cells, 0.580 cm³ deficit, no 3x3, 0 hulls.
- #16 at [202, 299]: 2 cells, 0.232 cm³ deficit, no 3x3, 0 hulls.
- #17 at [213, 101]: 13 cells, 8.152 cm³ deficit, no 3x3, 0 hulls.
back: 2/3 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1186, 'max_short_mm': 18.7659, 'phantom_cells': 25, 'max_phantom_mm': 45.7888}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.2124, 'phantom_cells': 25, 'max_phantom_mm': 45.7888}.

- #1 at [25, 164]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #2 at [27, 160]: 271 cells, 75.985 cm³ deficit, accepted, 1 hulls.
- #3 at [36, 164]: 914 cells, 226.926 cm³ deficit, accepted, 2 hulls.


## Release checks

Final proxy: 52 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Legacy department label “home furniture and decor” narrowed to sofa by visual review: broad cushion span and raised back.
