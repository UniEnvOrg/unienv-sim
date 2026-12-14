# ABO B0853L358V: amazon brand – rivet lundberg contemporary upholstered counter-height barstool with brass legs, graphite

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 31 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 49 (budget 64). Lost through-rays and signed premature hits: 97 → 7. Baseline covered scan area 1.9115629 of 1.9115629 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,44,span,6,6,0,-0.03986112409999998,97,7,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0853kzw8b`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 49 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 5 hulls; skipped 68 without a hit and 0 with d>80 mm. Before {'missing': 68, 'short_cells': 1569, 'max_short_mm': 52.1684, 'phantom_cells': 126, 'max_phantom_mm': 88.8618}; after {'missing': 68, 'short_cells': 103, 'max_short_mm': 52.1684, 'phantom_cells': 126, 'max_phantom_mm': 88.8618}.

- #1 at [44, 1]: 55 cells, 11.657 cm³ deficit, no 3x3, 0 hulls.
- #2 at [44, 71]: 607 cells, 81.432 cm³ deficit, accepted, 1 hulls.
- #3 at [45, 4]: 530 cells, 61.982 cm³ deficit, accepted, 1 hulls.
- #4 at [77, 20]: 148 cells, 15.868 cm³ deficit, accepted, 1 hulls.
- #5 at [86, 0]: 40 cells, 8.402 cm³ deficit, no 3x3, 0 hulls.
- #6 at [93, 24]: 54 cells, 5.526 cm³ deficit, accepted, 1 hulls.
- #7 at [109, 91]: 1 cells, 0.163 cm³ deficit, no 3x3, 0 hulls.
- #8 at [111, 24]: 127 cells, 19.202 cm³ deficit, accepted, 1 hulls.
- #9 at [112, 9]: 7 cells, 5.034 cm³ deficit, no 3x3, 0 hulls.
back: 3/7 patches, 3 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 324, 'max_short_mm': 13.2249, 'phantom_cells': 0, 'max_phantom_mm': 1.1527}; after {'missing': 1, 'short_cells': 15, 'max_short_mm': 9.5832, 'phantom_cells': 0, 'max_phantom_mm': 2.3972}.

- #1 at [5, 187]: 27 cells, 3.754 cm³ deficit, accepted, 1 hulls.
- #2 at [5, 205]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #3 at [6, 198]: 93 cells, 19.178 cm³ deficit, accepted, 1 hulls.
- #4 at [31, 198]: 4 cells, 0.498 cm³ deficit, no 3x3, 0 hulls.
- #5 at [57, 186]: 189 cells, 37.961 cm³ deficit, accepted, 1 hulls.
- #6 at [84, 202]: 3 cells, 0.405 cm³ deficit, no 3x3, 0 hulls.
- #7 at [85, 174]: 7 cells, 1.487 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 57 convex hulls including 8 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
