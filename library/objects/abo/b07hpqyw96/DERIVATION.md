# ABO B07HPQYW96: grey upholstered sofa

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

36 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 35 → 36 (budget 64). Lost through-rays and signed premature hits: 9 → 5. Baseline covered scan area 9.2916344 of 9.2916344 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,42,1,6,6,1,-0.5177021039999998,9,5,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 36 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/5 patches, 6 hulls; skipped 14 without a hit and 43 with d>80 mm. Before {'missing': 14, 'short_cells': 3542, 'max_short_mm': 246.0596, 'phantom_cells': 5300, 'max_phantom_mm': 28.2569}; after {'missing': 14, 'short_cells': 49, 'max_short_mm': 246.0596, 'phantom_cells': 5453, 'max_phantom_mm': 28.2569}.

- #1 at [68, 167]: 2233 cells, 329.715 cm³ deficit, accepted, 3 hulls.
- #2 at [74, 130]: 5 cells, 0.509 cm³ deficit, no 3x3, 0 hulls.
- #3 at [79, 44]: 304 cells, 64.388 cm³ deficit, accepted, 1 hulls.
- #4 at [155, 43]: 956 cells, 517.939 cm³ deficit, accepted, 2 hulls.
- #5 at [156, 43]: 1 cells, 0.136 cm³ deficit, no 3x3, 0 hulls.
back: 5/9 patches, 8 hulls; skipped 12 without a hit and 0 with d>80 mm. Before {'missing': 12, 'short_cells': 1708, 'max_short_mm': 55.6415, 'phantom_cells': 969, 'max_phantom_mm': 31.531}; after {'missing': 12, 'short_cells': 8, 'max_short_mm': 4.9136, 'phantom_cells': 971, 'max_phantom_mm': 31.531}.

- #1 at [174, 112]: 930 cells, 236.110 cm³ deficit, accepted, 2 hulls.
- #2 at [212, 167]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #3 at [224, 158]: 281 cells, 38.320 cm³ deficit, accepted, 1 hulls.
- #4 at [236, 154]: 4 cells, 0.458 cm³ deficit, no 3x3, 0 hulls.
- #5 at [246, 142]: 2 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #6 at [263, 165]: 144 cells, 17.942 cm³ deficit, accepted, 1 hulls.
- #7 at [272, 138]: 37 cells, 4.646 cm³ deficit, accepted, 1 hulls.
- #8 at [289, 153]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #9 at [291, 114]: 308 cells, 66.421 cm³ deficit, accepted, 3 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07g33z53n`. Separate package, not an alias.
