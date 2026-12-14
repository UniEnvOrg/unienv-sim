# ABO B0719WQGYJ: amazon brand – rivet emerly modern living room chair, pewter

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

22 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 20 → 22 (budget 64). Lost through-rays and signed premature hits: 9 → 5. Baseline covered scan area 7.8535182 of 7.8723762 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,4,span,8,8,1,-0.14579599439999996,9,7,keep
coarse0,6,span,9,21,1,0.0,7,5,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b072pz4lq2`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 22 unchanged existing pieces + 17 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/9 patches, 11 hulls; skipped 0 without a hit and 46 with d>80 mm. Before {'missing': 0, 'short_cells': 9965, 'max_short_mm': 184.9164, 'phantom_cells': 0, 'max_phantom_mm': 3.0376}; after {'missing': 0, 'short_cells': 89, 'max_short_mm': 184.9164, 'phantom_cells': 1, 'max_phantom_mm': 4.6605}.

- #1 at [57, 32]: 2 cells, 2.612 cm³ deficit, no 3x3, 0 hulls.
- #2 at [57, 173]: 6 cells, 5.705 cm³ deficit, no 3x3, 0 hulls.
- #3 at [58, 34]: 1 cells, 1.813 cm³ deficit, no 3x3, 0 hulls.
- #4 at [59, 33]: 1 cells, 1.210 cm³ deficit, no 3x3, 0 hulls.
- #5 at [62, 33]: 429 cells, 366.273 cm³ deficit, accepted, 8 hulls.
- #6 at [63, 40]: 9427 cells, 1929.154 cm³ deficit, accepted, 3 hulls.
- #7 at [158, 174]: 12 cells, 19.255 cm³ deficit, no 3x3, 0 hulls.
- #8 at [170, 39]: 8 cells, 1.003 cm³ deficit, no 3x3, 0 hulls.
- #9 at [175, 88]: 33 cells, 19.829 cm³ deficit, no 3x3, 0 hulls.
back: 6/7 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2352, 'max_short_mm': 17.3034, 'phantom_cells': 0, 'max_phantom_mm': 3.7628}; after {'missing': 0, 'short_cells': 4, 'max_short_mm': 7.1075, 'phantom_cells': 0, 'max_phantom_mm': 3.7628}.

- #1 at [34, 116]: 322 cells, 49.669 cm³ deficit, accepted, 1 hulls.
- #2 at [35, 165]: 184 cells, 32.081 cm³ deficit, accepted, 1 hulls.
- #3 at [49, 138]: 1392 cells, 167.671 cm³ deficit, accepted, 1 hulls.
- #4 at [121, 159]: 133 cells, 15.787 cm³ deficit, accepted, 1 hulls.
- #5 at [128, 136]: 250 cells, 31.798 cm³ deficit, accepted, 1 hulls.
- #6 at [166, 153]: 67 cells, 8.351 cm³ deficit, accepted, 1 hulls.
- #7 at [172, 118]: 4 cells, 0.581 cm³ deficit, no 3x3, 0 hulls.


## Release checks

Final proxy: 39 convex hulls including 17 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Upright +Y back to -X via +90 degrees about Z; front +X, no scaling. Confirmed on G13 panel.
