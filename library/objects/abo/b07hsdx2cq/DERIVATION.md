# ABO B07HSDX2CQ: amazon brand – rivet whit contemporary upholstered counter height stool with gold accents, navy velvet

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

34 bounded convex pieces. Connected components subdivided by 15 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 31 → 34 (budget 64). Lost through-rays and signed premature hits: 56 → 28. Baseline covered scan area 1.3445792 of 1.3445792 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,43,span,12,12,1,-0.07509599439999998,56,40,keep
coarse1,40,span,0,0,2,0.6660544247999998,40,34,keep
coarse1,40,span,14,32,2,0.6660544247999998,34,28,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Multi-material input: omitted explicit unit base-colour factors before atlas packing (glTF default preserved); original GLB used for the source digest.

Separate variant of `objects/abo/b07hsdtr8h`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 34 unchanged existing pieces + 18 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/8 patches, 14 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 2162, 'max_short_mm': 79.7178, 'phantom_cells': 0, 'max_phantom_mm': 1.0891}; after {'missing': 0, 'short_cells': 21, 'max_short_mm': 4.0962, 'phantom_cells': 0, 'max_phantom_mm': 3.3792}.

- #1 at [26, 47]: 261 cells, 28.912 cm³ deficit, accepted, 1 hulls.
- #2 at [36, 6]: 314 cells, 60.838 cm³ deficit, accepted, 5 hulls.
- #3 at [43, 91]: 264 cells, 69.788 cm³ deficit, accepted, 4 hulls.
- #4 at [44, 23]: 941 cells, 109.538 cm³ deficit, accepted, 1 hulls.
- #5 at [49, 4]: 22 cells, 13.467 cm³ deficit, accepted, 1 hulls.
- #6 at [49, 98]: 23 cells, 14.214 cm³ deficit, accepted, 1 hulls.
- #7 at [53, 87]: 21 cells, 2.124 cm³ deficit, no 3x3, 0 hulls.
- #8 at [94, 28]: 316 cells, 70.614 cm³ deficit, accepted, 1 hulls.
back: 4/7 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 349, 'max_short_mm': 23.2624, 'phantom_cells': 66, 'max_phantom_mm': 8.9384}; after {'missing': 0, 'short_cells': 8, 'max_short_mm': 8.4039, 'phantom_cells': 66, 'max_phantom_mm': 8.9384}.

- #1 at [8, 164]: 109 cells, 33.799 cm³ deficit, accepted, 1 hulls.
- #2 at [21, 175]: 18 cells, 3.613 cm³ deficit, accepted, 1 hulls.
- #3 at [27, 176]: 157 cells, 32.841 cm³ deficit, accepted, 1 hulls.
- #4 at [82, 179]: 3 cells, 0.395 cm³ deficit, no 3x3, 0 hulls.
- #5 at [88, 160]: 2 cells, 0.236 cm³ deficit, no 3x3, 0 hulls.
- #6 at [88, 177]: 3 cells, 0.481 cm³ deficit, no 3x3, 0 hulls.
- #7 at [91, 164]: 57 cells, 14.302 cm³ deficit, accepted, 1 hulls.


## Release checks

Final proxy: 52 convex hulls including 18 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
