# ABO B07HZ6BJZ2: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 25 → 9. Baseline covered scan area 5.5601868 of 5.5601868 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,27,span,9,9,2,0.5733333882999999,25,24,keep
fine1,77,0,25,24,2,0.3245283329999999,24,20,keep
fine1,77,0,9,48,2,0.3245283329999999,20,13,keep
fine1,98,0,27,51,2,0.40566041624999993,13,11,keep
fine1,134,1,35,31,0,-0.206079542,11,10,keep
fine1,134,0,38,33,0,-0.206079542,10,9,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 54 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/6 patches, 3 hulls; skipped 0 without a hit and 2 with d>80 mm. Before {'missing': 0, 'short_cells': 13217, 'max_short_mm': 90.0806, 'phantom_cells': 1, 'max_phantom_mm': 4.9384}; after {'missing': 0, 'short_cells': 12834, 'max_short_mm': 90.0806, 'phantom_cells': 1, 'max_phantom_mm': 4.9384}.

- #1 at [66, 11]: 11 cells, 9.562 cm³ deficit, no 3x3, 0 hulls.
- #2 at [67, 138]: 14 cells, 19.995 cm³ deficit, no 3x3, 0 hulls.
- #3 at [72, 67]: 210 cells, 121.505 cm³ deficit, accepted, 1 hulls.
- #4 at [73, 23]: 152 cells, 51.972 cm³ deficit, accepted, 1 hulls.
- #5 at [87, 12]: 12807 cells, 3495.572 cm³ deficit, remaining budget, 0 hulls.
- #6 at [196, 14]: 21 cells, 4.561 cm³ deficit, accepted, 1 hulls.
back: 5/9 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3719, 'max_short_mm': 33.8143, 'phantom_cells': 273, 'max_phantom_mm': 19.3897}; after {'missing': 0, 'short_cells': 7, 'max_short_mm': 4.7145, 'phantom_cells': 273, 'max_phantom_mm': 19.3897}.

- #1 at [13, 193]: 1932 cells, 574.250 cm³ deficit, accepted, 1 hulls.
- #2 at [15, 170]: 123 cells, 16.388 cm³ deficit, accepted, 1 hulls.
- #3 at [16, 142]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #4 at [25, 192]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [27, 168]: 852 cells, 113.706 cm³ deficit, accepted, 1 hulls.
- #6 at [86, 168]: 683 cells, 93.032 cm³ deficit, accepted, 1 hulls.
- #7 at [98, 153]: 122 cells, 21.521 cm³ deficit, accepted, 1 hulls.
- #8 at [129, 147]: 4 cells, 0.434 cm³ deficit, no 3x3, 0 hulls.
- #9 at [132, 146]: 1 cells, 0.106 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: unsplittable, 9 residual horizontal events. Final proxy: 62 convex pieces. No motion or articulation claimed.
