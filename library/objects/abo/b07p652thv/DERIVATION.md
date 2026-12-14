# ABO B07P652THV: amazonbasics classic shoe bench with lift-top compartment and 3 storage cubbies - white oak

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

17 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 14 → 17 (budget 64). Lost through-rays and signed premature hits: 24 → 12. Baseline covered scan area 5.2615920 of 5.2615920 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,218,0,7,7,0,-0.17984211600000002,24,16,keep
fine1,1,0,9,8,0,-0.17984211600000002,16,13,keep
fine1,219,0,8,15,0,-0.08992105800000001,13,12,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07p64zjqg`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 17 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/5 patches, 0 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 327, 'max_short_mm': 39.9407, 'phantom_cells': 52, 'max_phantom_mm': 4.2217}; after {'missing': 1, 'short_cells': 327, 'max_short_mm': 39.9407, 'phantom_cells': 52, 'max_phantom_mm': 4.2217}.

- #1 at [45, 79]: 33 cells, 15.542 cm³ deficit, no 3x3, 0 hulls.
- #2 at [69, 0]: 193 cells, 76.918 cm³ deficit, no 3x3, 0 hulls.
- #3 at [100, 78]: 88 cells, 29.841 cm³ deficit, no 3x3, 0 hulls.
- #4 at [178, 4]: 2 cells, 1.993 cm³ deficit, no 3x3, 0 hulls.
- #5 at [178, 33]: 11 cells, 1.553 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 17 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Seat-only check: unobstructed from above, 50/50 mutual hits on the centre and 7×7 fixed top-down grid, no backrest. All three fixed cubbies face -Y; 81/81 accessible shelf samples.
