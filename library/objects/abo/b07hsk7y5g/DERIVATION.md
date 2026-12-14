# ABO B07HSK7Y5G: amazon brand – rivet whit contemporary upholstered bar stool with gold accents, navy velvet

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

26 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 24 → 26 (budget 64). Lost through-rays and signed premature hits: 39 → 11. Baseline covered scan area 1.3191325 of 1.3191325 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,203,span,0,0,1,-0.15416699999999997,39,30,keep
fine0,203,0,14,13,1,-0.15416699999999997,30,11,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07tzrlnfv`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 26 unchanged existing pieces + 24 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 8/9 patches, 19 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1449, 'max_short_mm': 73.6015, 'phantom_cells': 22, 'max_phantom_mm': 35.9196}; after {'missing': 0, 'short_cells': 2, 'max_short_mm': 6.2173, 'phantom_cells': 23, 'max_phantom_mm': 35.9196}.

- #1 at [26, 42]: 176 cells, 19.103 cm³ deficit, accepted, 1 hulls.
- #2 at [37, 88]: 217 cells, 58.057 cm³ deficit, accepted, 7 hulls.
- #3 at [39, 3]: 80 cells, 27.968 cm³ deficit, accepted, 6 hulls.
- #4 at [44, 24]: 207 cells, 21.953 cm³ deficit, accepted, 1 hulls.
- #5 at [46, 99]: 2 cells, 0.301 cm³ deficit, no 3x3, 0 hulls.
- #6 at [55, 10]: 24 cells, 2.533 cm³ deficit, accepted, 1 hulls.
- #7 at [63, 23]: 437 cells, 50.716 cm³ deficit, accepted, 1 hulls.
- #8 at [64, 8]: 65 cells, 26.916 cm³ deficit, accepted, 1 hulls.
- #9 at [89, 28]: 241 cells, 52.571 cm³ deficit, accepted, 1 hulls.
back: 5/8 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 290, 'max_short_mm': 21.1132, 'phantom_cells': 297, 'max_phantom_mm': 36.8301}; after {'missing': 0, 'short_cells': 6, 'max_short_mm': 8.4349, 'phantom_cells': 297, 'max_phantom_mm': 36.8301}.

- #1 at [7, 184]: 45 cells, 10.567 cm³ deficit, accepted, 1 hulls.
- #2 at [15, 184]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #3 at [15, 188]: 19 cells, 3.037 cm³ deficit, accepted, 1 hulls.
- #4 at [20, 193]: 14 cells, 2.860 cm³ deficit, accepted, 1 hulls.
- #5 at [24, 195]: 141 cells, 27.056 cm³ deficit, accepted, 1 hulls.
- #6 at [78, 197]: 2 cells, 0.308 cm³ deficit, no 3x3, 0 hulls.
- #7 at [84, 196]: 3 cells, 0.511 cm³ deficit, no 3x3, 0 hulls.
- #8 at [87, 181]: 65 cells, 11.343 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 50 convex hulls including 24 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
