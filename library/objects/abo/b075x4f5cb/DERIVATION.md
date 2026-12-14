# ABO B075X4F5CB: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 7.6695439 of 7.6695439 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,41311,early,14,14,1,0.003994550161724897,3465,3051,keep
depth-z,20444,early,14,48,1,-0.37149316504043134,3082,2706,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 553.45 cm² (4.315%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 50 unchanged existing pieces + 11 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/18 patches, 10 hulls; skipped 17 without a hit and 468 with d>80 mm. Before {'missing': 17, 'short_cells': 21599, 'max_short_mm': 197.7972, 'phantom_cells': 25, 'max_phantom_mm': 61.7057}; after {'missing': 17, 'short_cells': 14138, 'max_short_mm': 197.7972, 'phantom_cells': 40, 'max_phantom_mm': 61.7057}.

- #1 at [54, 25]: 1 cells, 0.199 cm³ deficit, no 3x3, 0 hulls.
- #2 at [55, 270]: 1 cells, 0.188 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 114]: 29 cells, 14.496 cm³ deficit, no 3x3, 0 hulls.
- #4 at [61, 154]: 5 cells, 2.357 cm³ deficit, no 3x3, 0 hulls.
- #5 at [62, 27]: 13604 cells, 3346.846 cm³ deficit, no feasible cut, 0 hulls.
- #6 at [62, 150]: 3019 cells, 689.898 cm³ deficit, accepted, 5 hulls.
- #7 at [65, 29]: 1 cells, 0.261 cm³ deficit, no 3x3, 0 hulls.
- #8 at [66, 263]: 3 cells, 0.316 cm³ deficit, no 3x3, 0 hulls.
- #9 at [67, 147]: 3 cells, 1.849 cm³ deficit, no 3x3, 0 hulls.
- #10 at [68, 156]: 4383 cells, 1020.667 cm³ deficit, accepted, 4 hulls.
- #11 at [154, 162]: 38 cells, 4.169 cm³ deficit, accepted, 1 hulls.
- #12 at [169, 28]: 2 cells, 0.537 cm³ deficit, no 3x3, 0 hulls.
- #13 at [169, 34]: 11 cells, 1.160 cm³ deficit, no 3x3, 0 hulls.
- #14 at [172, 30]: 6 cells, 0.745 cm³ deficit, no 3x3, 0 hulls.
- #15 at [174, 37]: 11 cells, 1.484 cm³ deficit, no 3x3, 0 hulls.
- #16 at [174, 105]: 6 cells, 0.771 cm³ deficit, no 3x3, 0 hulls.
- #17 at [175, 157]: 2 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.
- #18 at [175, 166]: 6 cells, 0.614 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 8303, 'max_short_mm': 40.9725, 'phantom_cells': 329, 'max_phantom_mm': 21.5904}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9549, 'phantom_cells': 329, 'max_phantom_mm': 21.5904}.

- #1 at [22, 128]: 8303 cells, 3782.517 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 61 convex pieces. No motion or articulation claimed.
