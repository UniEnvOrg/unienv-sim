# ABO B07HZ8N1F5: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

54 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 54 (budget 64). Lost through-rays and signed premature hits: 25 → 9. Baseline covered scan area 5.5316166 of 5.5316166 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,27,span,9,9,2,0.5733333935999999,25,24,keep
fine1,77,0,25,24,2,0.3245283359999999,24,20,keep
fine1,77,0,9,48,2,0.3245283359999999,20,13,keep
fine1,98,0,27,51,2,0.4056604199999999,13,11,keep
fine1,134,1,35,31,0,-0.206079542,11,10,keep
fine1,134,0,38,33,0,-0.206079542,10,9,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 54 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/12 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 11393, 'max_short_mm': 46.8368, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 0, 'short_cells': 5233, 'max_short_mm': 31.7054, 'phantom_cells': 0, 'max_phantom_mm': 1.8645}.

- #1 at [77, 26]: 1 cells, 0.324 cm³ deficit, no 3x3, 0 hulls.
- #2 at [78, 28]: 3 cells, 1.151 cm³ deficit, no 3x3, 0 hulls.
- #3 at [78, 118]: 1 cells, 0.595 cm³ deficit, no 3x3, 0 hulls.
- #4 at [79, 33]: 3 cells, 1.262 cm³ deficit, no 3x3, 0 hulls.
- #5 at [79, 114]: 2 cells, 1.374 cm³ deficit, no 3x3, 0 hulls.
- #6 at [80, 37]: 4 cells, 1.697 cm³ deficit, no 3x3, 0 hulls.
- #7 at [80, 109]: 3 cells, 2.342 cm³ deficit, no 3x3, 0 hulls.
- #8 at [81, 44]: 3 cells, 1.237 cm³ deficit, no 3x3, 0 hulls.
- #9 at [84, 12]: 5222 cells, 1233.464 cm³ deficit, remaining budget, 0 hulls.
- #10 at [108, 12]: 5185 cells, 1128.656 cm³ deficit, accepted, 2 hulls.
- #11 at [120, 114]: 923 cells, 151.225 cm³ deficit, accepted, 1 hulls.
- #12 at [182, 118]: 43 cells, 4.533 cm³ deficit, accepted, 1 hulls.
back: 6/13 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 6078, 'max_short_mm': 33.8143, 'phantom_cells': 273, 'max_phantom_mm': 19.3897}; after {'missing': 0, 'short_cells': 15, 'max_short_mm': 5.1299, 'phantom_cells': 273, 'max_phantom_mm': 19.3897}.

- #1 at [13, 112]: 2343 cells, 438.423 cm³ deficit, accepted, 1 hulls.
- #2 at [13, 193]: 1932 cells, 574.250 cm³ deficit, accepted, 1 hulls.
- #3 at [15, 140]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #4 at [15, 170]: 123 cells, 16.388 cm³ deficit, accepted, 1 hulls.
- #5 at [16, 141]: 2 cells, 0.235 cm³ deficit, no 3x3, 0 hulls.
- #6 at [17, 143]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #7 at [18, 144]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #8 at [25, 192]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #9 at [27, 168]: 852 cells, 113.706 cm³ deficit, accepted, 1 hulls.
- #10 at [86, 168]: 683 cells, 93.032 cm³ deficit, accepted, 1 hulls.
- #11 at [98, 153]: 130 cells, 22.505 cm³ deficit, accepted, 1 hulls.
- #12 at [129, 145]: 8 cells, 0.913 cm³ deficit, no 3x3, 0 hulls.
- #13 at [133, 144]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: unsplittable, 9 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
