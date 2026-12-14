# ABO B072FVHRZ3: amazon brand – rivet revolve modern upholstered sofa with reversible sectional chaise, grey weave

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed grid had 8/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/20 patches, 6 hulls; skipped 80 without a hit and 391 with d>80 mm. Before {'missing': 80, 'short_cells': 23449, 'max_short_mm': 172.0871, 'phantom_cells': 450, 'max_phantom_mm': 277.1244}; after {'missing': 80, 'short_cells': 4371, 'max_short_mm': 172.0871, 'phantom_cells': 450, 'max_phantom_mm': 277.1244}.

- #1 at [83, 27]: 544 cells, 90.382 cm³ deficit, remaining budget, 0 hulls.
- #2 at [83, 111]: 1833 cells, 346.295 cm³ deficit, accepted, 1 hulls.
- #3 at [83, 245]: 1895 cells, 587.154 cm³ deficit, no feasible cut, 0 hulls.
- #4 at [83, 320]: 228 cells, 25.481 cm³ deficit, remaining budget, 0 hulls.
- #5 at [84, 147]: 3177 cells, 571.292 cm³ deficit, accepted, 2 hulls.
- #6 at [104, 32]: 4161 cells, 882.086 cm³ deficit, accepted, 1 hulls.
- #7 at [104, 271]: 8371 cells, 1654.288 cm³ deficit, accepted, 1 hulls.
- #8 at [106, 275]: 98 cells, 10.235 cm³ deficit, remaining budget, 0 hulls.
- #9 at [108, 353]: 108 cells, 11.058 cm³ deficit, remaining budget, 0 hulls.
- #10 at [144, 232]: 106 cells, 11.908 cm³ deficit, remaining budget, 0 hulls.
- #11 at [165, 152]: 1536 cells, 475.377 cm³ deficit, accepted, 1 hulls.
- #12 at [169, 257]: 2 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #13 at [171, 258]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #14 at [176, 151]: 18 cells, 2.021 cm³ deficit, remaining budget, 0 hulls.
- #15 at [178, 32]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #16 at [179, 34]: 3 cells, 0.308 cm³ deficit, no 3x3, 0 hulls.
- #17 at [179, 142]: 1 cells, 0.129 cm³ deficit, no 3x3, 0 hulls.
- #18 at [185, 404]: 510 cells, 153.308 cm³ deficit, remaining budget, 0 hulls.
- #19 at [280, 361]: 463 cells, 50.683 cm³ deficit, remaining budget, 0 hulls.
- #20 at [324, 270]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 10 hulls; skipped 0 without a hit and 18 with d>80 mm. Before {'missing': 0, 'short_cells': 21553, 'max_short_mm': 176.6646, 'phantom_cells': 54, 'max_phantom_mm': 47.4251}; after {'missing': 0, 'short_cells': 7261, 'max_short_mm': 176.6646, 'phantom_cells': 99, 'max_phantom_mm': 47.4251}.

- #1 at [27, 118]: 7306 cells, 2320.668 cm³ deficit, accepted, 3 hulls.
- #2 at [68, 118]: 23 cells, 2.585 cm³ deficit, no 3x3, 0 hulls.
- #3 at [118, 186]: 2 cells, 0.223 cm³ deficit, no 3x3, 0 hulls.
- #4 at [147, 118]: 7216 cells, 2103.671 cm³ deficit, remaining budget, 0 hulls.
- #5 at [193, 118]: 27 cells, 2.958 cm³ deficit, no 3x3, 0 hulls.
- #6 at [265, 118]: 6961 cells, 2323.739 cm³ deficit, accepted, 7 hulls.


## Release checks

Final proxy: 64 convex hulls including 16 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
