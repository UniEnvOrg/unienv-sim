# ABO B075X52BM1: taupe accent chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 181 → 38. Baseline covered scan area 6.1193797 of 6.1193797 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse1,44,span,13,13,0,-0.06135380509999999,181,60,keep
fine0,126,1,14,49,1,-0.2280168839999999,60,38,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 50 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/12 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5699, 'max_short_mm': 22.6934, 'phantom_cells': 2806, 'max_phantom_mm': 102.3179}; after {'missing': 0, 'short_cells': 4361, 'max_short_mm': 22.6934, 'phantom_cells': 2806, 'max_phantom_mm': 102.3179}.

- #1 at [75, 21]: 4307 cells, 683.442 cm³ deficit, remaining budget, 0 hulls.
- #2 at [75, 109]: 1195 cells, 241.039 cm³ deficit, accepted, 5 hulls.
- #3 at [129, 87]: 100 cells, 11.353 cm³ deficit, accepted, 1 hulls.
- #4 at [152, 2]: 43 cells, 5.710 cm³ deficit, accepted, 1 hulls.
- #5 at [152, 8]: 7 cells, 0.823 cm³ deficit, no 3x3, 0 hulls.
- #6 at [156, 18]: 10 cells, 1.342 cm³ deficit, no 3x3, 0 hulls.
- #7 at [159, 151]: 9 cells, 1.098 cm³ deficit, no 3x3, 0 hulls.
- #8 at [160, 11]: 4 cells, 0.450 cm³ deficit, no 3x3, 0 hulls.
- #9 at [161, 8]: 2 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #10 at [167, 131]: 2 cells, 0.321 cm³ deficit, no 3x3, 0 hulls.
- #11 at [167, 135]: 17 cells, 3.537 cm³ deficit, no 3x3, 0 hulls.
- #12 at [169, 12]: 3 cells, 0.368 cm³ deficit, no 3x3, 0 hulls.
back: 2/2 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3136, 'max_short_mm': 25.7315, 'phantom_cells': 25, 'max_phantom_mm': 12.6239}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.996, 'phantom_cells': 25, 'max_phantom_mm': 12.6239}.

- #1 at [18, 135]: 2964 cells, 935.897 cm³ deficit, accepted, 6 hulls.
- #2 at [22, 124]: 172 cells, 54.657 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075x4f5ns`. Separate package, not an alias.
