# ABO B08568W87M: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

28 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 23 → 28 (budget 64). Lost through-rays and signed premature hits: 138 → 4. Baseline covered scan area 1.7802529 of 1.7802529 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,2,span,9,9,0,-0.17755217759999997,138,45,keep
fine1,0,span,22,21,0,-0.19023447599999996,45,27,keep
fine1,0,span,9,23,2,0.023238669249999996,27,6,keep
depth+y,4746,early,7,7,2,0.1176893979184549,1629,1088,keep
depth-y,4746,early,9,8,2,0.1176893979184549,816,276,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +y early 129.35 cm² (8.502%), -y early 128.88 cm² (8.471%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 28 unchanged existing pieces + 12 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/7 patches, 5 hulls; skipped 129 without a hit and 0 with d>80 mm. Before {'missing': 129, 'short_cells': 1964, 'max_short_mm': 61.95, 'phantom_cells': 0, 'max_phantom_mm': 2.4947}; after {'missing': 129, 'short_cells': 82, 'max_short_mm': 10.7295, 'phantom_cells': 25, 'max_phantom_mm': 6.9169}.

- #1 at [35, 4]: 1348 cells, 349.831 cm³ deficit, accepted, 1 hulls.
- #2 at [36, 0]: 368 cells, 117.294 cm³ deficit, accepted, 1 hulls.
- #3 at [40, 29]: 80 cells, 13.279 cm³ deficit, no 3x3, 0 hulls.
- #4 at [55, 46]: 122 cells, 12.773 cm³ deficit, accepted, 1 hulls.
- #5 at [75, 5]: 23 cells, 2.490 cm³ deficit, accepted, 1 hulls.
- #6 at [96, 19]: 21 cells, 2.135 cm³ deficit, accepted, 1 hulls.
- #7 at [111, 6]: 2 cells, 0.201 cm³ deficit, no 3x3, 0 hulls.
back: 6/8 patches, 7 hulls; skipped 4 without a hit and 0 with d>80 mm. Before {'missing': 4, 'short_cells': 4180, 'max_short_mm': 25.1168, 'phantom_cells': 8, 'max_phantom_mm': 4.7361}; after {'missing': 4, 'short_cells': 49, 'max_short_mm': 8.4659, 'phantom_cells': 8, 'max_phantom_mm': 4.7361}.

- #1 at [1, 136]: 30 cells, 4.966 cm³ deficit, no 3x3, 0 hulls.
- #2 at [1, 122]: 3925 cells, 696.634 cm³ deficit, accepted, 2 hulls.
- #3 at [2, 106]: 24 cells, 3.680 cm³ deficit, accepted, 1 hulls.
- #4 at [2, 123]: 19 cells, 2.858 cm³ deficit, no 3x3, 0 hulls.
- #5 at [98, 153]: 92 cells, 14.411 cm³ deficit, accepted, 1 hulls.
- #6 at [99, 106]: 24 cells, 3.482 cm³ deficit, accepted, 1 hulls.
- #7 at [99, 123]: 23 cells, 3.183 cm³ deficit, accepted, 1 hulls.
- #8 at [99, 136]: 43 cells, 6.840 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 4 residual horizontal events. Final proxy: 40 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
