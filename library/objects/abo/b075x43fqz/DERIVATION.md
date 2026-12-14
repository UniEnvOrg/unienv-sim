# ABO B075X43FQZ: white accent chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 36 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 148 → 14. Baseline covered scan area 6.0719299 of 6.0719299 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,126,1,11,11,2,0.4582450352499999,148,149,no_gain
fine0,133,1,11,11,2,0.4823631949999999,148,149,no_gain
fine0,140,1,11,11,2,0.5064813547499998,148,149,no_gain
fine0,147,1,11,11,2,0.5305995144999999,148,35,keep
fine0,126,1,11,48,1,-0.2269176539999999,35,14,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 50 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/13 patches, 13 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5531, 'max_short_mm': 23.6458, 'phantom_cells': 2719, 'max_phantom_mm': 368.481}; after {'missing': 0, 'short_cells': 120, 'max_short_mm': 23.6458, 'phantom_cells': 2719, 'max_phantom_mm': 368.481}.

- #1 at [74, 19]: 2 cells, 1.005 cm³ deficit, no 3x3, 0 hulls.
- #2 at [75, 106]: 1358 cells, 282.034 cm³ deficit, accepted, 4 hulls.
- #3 at [77, 20]: 3708 cells, 601.870 cm³ deficit, accepted, 7 hulls.
- #4 at [82, 53]: 219 cells, 29.935 cm³ deficit, accepted, 1 hulls.
- #5 at [129, 86]: 126 cells, 14.217 cm³ deficit, accepted, 1 hulls.
- #6 at [151, 0]: 59 cells, 7.533 cm³ deficit, remaining budget, 0 hulls.
- #7 at [152, 8]: 7 cells, 0.828 cm³ deficit, no 3x3, 0 hulls.
- #8 at [158, 14]: 23 cells, 2.839 cm³ deficit, remaining budget, 0 hulls.
- #9 at [163, 150]: 6 cells, 0.883 cm³ deficit, no 3x3, 0 hulls.
- #10 at [167, 0]: 3 cells, 0.422 cm³ deficit, no 3x3, 0 hulls.
- #11 at [167, 135]: 16 cells, 3.435 cm³ deficit, no 3x3, 0 hulls.
- #12 at [168, 20]: 1 cells, 0.115 cm³ deficit, no 3x3, 0 hulls.
- #13 at [169, 11]: 3 cells, 0.359 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 1 hulls; skipped 1 without a hit and 0 with d>80 mm. Before {'missing': 1, 'short_cells': 47, 'max_short_mm': 29.8499, 'phantom_cells': 748, 'max_phantom_mm': 183.5228}; after {'missing': 1, 'short_cells': 0, 'max_short_mm': 3.8625, 'phantom_cells': 748, 'max_phantom_mm': 183.5228}.

- #1 at [131, 158]: 47 cells, 15.699 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075x4f5ns`. Separate package, not an alias.
