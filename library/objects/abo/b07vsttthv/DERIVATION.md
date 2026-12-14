# ABO B07VSTTTHV: amazon brand - movian galga - poltrona, effetto pelle brandy

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 108 → 33. Baseline covered scan area 3.9645354 of 3.9660405 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,8,span,0,0,2,0.13649997789999996,108,81,keep
coarse0,4,span,23,22,1,-0.13720000279999994,81,68,keep
fine0,26,0,5,4,1,0.1960000039999999,68,60,keep
fine0,29,0,5,52,1,-0.19600000399999995,60,51,keep
fine0,46,0,1,49,1,0.09800000199999995,51,47,keep
fine0,37,0,7,55,1,-0.09800000199999997,47,41,keep
fine0,39,0,28,51,1,0.09800000199999995,41,33,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07vnl8xbk`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 55 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/10 patches, 3 hulls; skipped 0 without a hit and 19 with d>80 mm. Before {'missing': 0, 'short_cells': 5050, 'max_short_mm': 94.5522, 'phantom_cells': 68, 'max_phantom_mm': 26.9988}; after {'missing': 0, 'short_cells': 4917, 'max_short_mm': 94.5522, 'phantom_cells': 68, 'max_phantom_mm': 26.9988}.

- #1 at [69, 47]: 4847 cells, 997.689 cm³ deficit, remaining budget, 0 hulls.
- #2 at [82, 137]: 11 cells, 7.815 cm³ deficit, no 3x3, 0 hulls.
- #3 at [96, 137]: 129 cells, 54.521 cm³ deficit, accepted, 3 hulls.
- #4 at [158, 79]: 3 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #5 at [161, 71]: 16 cells, 1.643 cm³ deficit, no 3x3, 0 hulls.
- #6 at [165, 146]: 3 cells, 4.794 cm³ deficit, no 3x3, 0 hulls.
- #7 at [166, 144]: 2 cells, 0.226 cm³ deficit, no 3x3, 0 hulls.
- #8 at [167, 47]: 1 cells, 1.963 cm³ deficit, no 3x3, 0 hulls.
- #9 at [168, 48]: 2 cells, 0.322 cm³ deficit, no 3x3, 0 hulls.
- #10 at [168, 126]: 17 cells, 2.042 cm³ deficit, no 3x3, 0 hulls.
back: 1/2 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 12, 'max_short_mm': 7.4344, 'phantom_cells': 7212, 'max_phantom_mm': 161.0466}; after {'missing': 0, 'short_cells': 1, 'max_short_mm': 4.938, 'phantom_cells': 7212, 'max_phantom_mm': 161.0466}.

- #1 at [138, 164]: 1 cells, 0.123 cm³ deficit, no 3x3, 0 hulls.
- #2 at [149, 202]: 11 cells, 1.691 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 59 convex hulls including 4 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
