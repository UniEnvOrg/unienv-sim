# ABO B07DBDT6YG: dark grey stool with a tufted back

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

40 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 40 → 40 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 1.4682645 of 1.4835353 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07db92hyd`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 40 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/13 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 393, 'max_short_mm': 14.7672, 'phantom_cells': 852, 'max_phantom_mm': 7.0587}; after {'missing': 0, 'short_cells': 45, 'max_short_mm': 12.1297, 'phantom_cells': 852, 'max_phantom_mm': 7.0587}.

- #1 at [31, 25]: 2 cells, 0.397 cm³ deficit, no 3x3, 0 hulls.
- #2 at [31, 30]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #3 at [31, 54]: 1 cells, 0.175 cm³ deficit, no 3x3, 0 hulls.
- #4 at [31, 58]: 1 cells, 0.187 cm³ deficit, no 3x3, 0 hulls.
- #5 at [31, 64]: 177 cells, 25.006 cm³ deficit, accepted, 2 hulls.
- #6 at [32, 5]: 21 cells, 3.717 cm³ deficit, no 3x3, 0 hulls.
- #7 at [32, 19]: 6 cells, 0.737 cm³ deficit, no 3x3, 0 hulls.
- #8 at [32, 48]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #9 at [32, 52]: 2 cells, 0.222 cm³ deficit, no 3x3, 0 hulls.
- #10 at [32, 59]: 5 cells, 0.735 cm³ deficit, no 3x3, 0 hulls.
- #11 at [35, 65]: 103 cells, 11.139 cm³ deficit, accepted, 1 hulls.
- #12 at [36, 3]: 68 cells, 7.795 cm³ deficit, accepted, 1 hulls.
- #13 at [98, 4]: 5 cells, 0.515 cm³ deficit, no 3x3, 0 hulls.
back: 3/8 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 365, 'max_short_mm': 8.5815, 'phantom_cells': 703, 'max_phantom_mm': 27.2464}; after {'missing': 0, 'short_cells': 70, 'max_short_mm': 7.9303, 'phantom_cells': 703, 'max_phantom_mm': 27.2464}.

- #1 at [2, 131]: 17 cells, 2.809 cm³ deficit, no 3x3, 0 hulls.
- #2 at [2, 153]: 11 cells, 1.392 cm³ deficit, no 3x3, 0 hulls.
- #3 at [3, 166]: 62 cells, 9.112 cm³ deficit, accepted, 1 hulls.
- #4 at [8, 136]: 211 cells, 31.711 cm³ deficit, accepted, 1 hulls.
- #5 at [33, 140]: 5 cells, 0.549 cm³ deficit, no 3x3, 0 hulls.
- #6 at [75, 165]: 22 cells, 3.326 cm³ deficit, accepted, 1 hulls.
- #7 at [81, 156]: 31 cells, 4.407 cm³ deficit, no 3x3, 0 hulls.
- #8 at [82, 145]: 6 cells, 0.625 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 47 convex hulls including 7 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
