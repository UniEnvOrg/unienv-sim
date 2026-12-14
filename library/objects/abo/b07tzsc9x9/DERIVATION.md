# ABO B07TZSC9X9: stool

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 41 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 39 → 24. Baseline covered scan area 1.6174253 of 1.6174253 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,0,span,11,11,0,-0.17125371599999997,39,30,keep
fine1,1,span,13,12,0,-0.11416914399999999,30,27,keep
fine1,2,span,14,51,0,-0.05708457199999999,27,24,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 51 unchanged existing pieces + 13 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/11 patches, 9 hulls; skipped 42 without a hit and 0 with d>80 mm. Before {'missing': 42, 'short_cells': 1711, 'max_short_mm': 36.2267, 'phantom_cells': 57, 'max_phantom_mm': 5.2132}; after {'missing': 42, 'short_cells': 196, 'max_short_mm': 10.3303, 'phantom_cells': 61, 'max_phantom_mm': 5.2132}.

- #1 at [31, 74]: 512 cells, 96.735 cm³ deficit, accepted, 4 hulls.
- #2 at [32, 1]: 62 cells, 10.336 cm³ deficit, remaining budget, 0 hulls.
- #3 at [34, 8]: 64 cells, 9.183 cm³ deficit, no 3x3, 0 hulls.
- #4 at [34, 71]: 5 cells, 0.614 cm³ deficit, no 3x3, 0 hulls.
- #5 at [48, 32]: 361 cells, 48.506 cm³ deficit, accepted, 1 hulls.
- #6 at [52, 4]: 6 cells, 0.627 cm³ deficit, no 3x3, 0 hulls.
- #7 at [63, 1]: 50 cells, 6.501 cm³ deficit, remaining budget, 0 hulls.
- #8 at [66, 42]: 132 cells, 14.871 cm³ deficit, accepted, 1 hulls.
- #9 at [81, 0]: 128 cells, 27.053 cm³ deficit, accepted, 2 hulls.
- #10 at [106, 9]: 382 cells, 68.976 cm³ deficit, accepted, 1 hulls.
- #11 at [110, 4]: 9 cells, 1.111 cm³ deficit, no 3x3, 0 hulls.
back: 2/6 patches, 4 hulls; skipped 5 without a hit and 0 with d>80 mm. Before {'missing': 5, 'short_cells': 2693, 'max_short_mm': 19.0759, 'phantom_cells': 15, 'max_phantom_mm': 4.7674}; after {'missing': 5, 'short_cells': 94, 'max_short_mm': 14.4309, 'phantom_cells': 15, 'max_phantom_mm': 4.7674}.

- #1 at [1, 156]: 80 cells, 11.948 cm³ deficit, remaining budget, 0 hulls.
- #2 at [1, 156]: 1924 cells, 422.416 cm³ deficit, accepted, 3 hulls.
- #3 at [14, 160]: 665 cells, 114.056 cm³ deficit, accepted, 1 hulls.
- #4 at [45, 194]: 10 cells, 1.016 cm³ deficit, no 3x3, 0 hulls.
- #5 at [88, 192]: 13 cells, 1.489 cm³ deficit, no 3x3, 0 hulls.
- #6 at [88, 202]: 1 cells, 0.361 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 24 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
