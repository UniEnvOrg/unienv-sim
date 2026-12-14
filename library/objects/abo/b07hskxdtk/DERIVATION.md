# ABO B07HSKXDTK: amazon brand – rivet whit contemporary upholstered bar stool with gold accents, juniper blue

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 15 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 27 → 30 (budget 64). Lost through-rays and signed premature hits: 47 → 27. Baseline covered scan area 1.3987172 of 1.3987172 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,197,1,12,12,1,-0.10727999199999999,47,40,keep
fine0,196,0,0,0,1,-0.16091998799999996,40,33,keep
fine0,199,0,14,28,1,0.0,33,27,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07hsk7y5m`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 30 unchanged existing pieces + 18 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/8 patches, 14 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2164, 'max_short_mm': 79.7178, 'phantom_cells': 0, 'max_phantom_mm': 1.0891}; after {'missing': 0, 'short_cells': 21, 'max_short_mm': 4.0962, 'phantom_cells': 0, 'max_phantom_mm': 3.3792}.

- #1 at [26, 47]: 261 cells, 28.914 cm³ deficit, accepted, 1 hulls.
- #2 at [36, 6]: 314 cells, 60.837 cm³ deficit, accepted, 5 hulls.
- #3 at [43, 91]: 264 cells, 69.788 cm³ deficit, accepted, 4 hulls.
- #4 at [44, 23]: 941 cells, 109.539 cm³ deficit, accepted, 1 hulls.
- #5 at [49, 4]: 23 cells, 14.089 cm³ deficit, accepted, 1 hulls.
- #6 at [49, 98]: 24 cells, 14.859 cm³ deficit, accepted, 1 hulls.
- #7 at [53, 87]: 21 cells, 2.124 cm³ deficit, no 3x3, 0 hulls.
- #8 at [94, 28]: 316 cells, 70.614 cm³ deficit, accepted, 1 hulls.
back: 3/6 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 347, 'max_short_mm': 23.0621, 'phantom_cells': 64, 'max_phantom_mm': 8.9393}; after {'missing': 0, 'short_cells': 8, 'max_short_mm': 8.2356, 'phantom_cells': 64, 'max_phantom_mm': 8.9393}.

- #1 at [8, 186]: 107 cells, 33.538 cm³ deficit, accepted, 1 hulls.
- #2 at [21, 196]: 177 cells, 35.581 cm³ deficit, accepted, 2 hulls.
- #3 at [82, 200]: 2 cells, 0.306 cm³ deficit, no 3x3, 0 hulls.
- #4 at [88, 181]: 3 cells, 0.347 cm³ deficit, no 3x3, 0 hulls.
- #5 at [88, 199]: 3 cells, 0.524 cm³ deficit, no 3x3, 0 hulls.
- #6 at [91, 185]: 55 cells, 13.918 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 48 convex hulls including 18 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
