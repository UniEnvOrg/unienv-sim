# ABO B0723H8HN3: taupe upholstered ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

34 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 30 → 34 (budget 64). Lost through-rays and signed premature hits: 23 → 11. Baseline covered scan area 6.8236550 of 6.8236550 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,span,0,0,1,-0.351152106,23,14,keep
depth-z,17909,early,1,31,0,0.0,32749,16354,keep
depth-z,52857,early,2,33,1,0.11585223064846417,16356,10987,keep
depth-z,52733,early,1,32,1,0.11585223064846417,8079,2742,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 5225.23 cm² (37.594%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.




## seat-v1/A6 calibration only; 34 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/9 patches, 9 hulls; skipped 0 without a hit and 9 with d>80 mm. Before {'missing': 0, 'short_cells': 17589, 'max_short_mm': 155.473, 'phantom_cells': 2217, 'max_phantom_mm': 6.2602}; after {'missing': 0, 'short_cells': 34, 'max_short_mm': 155.473, 'phantom_cells': 2354, 'max_phantom_mm': 6.2602}.

- #1 at [60, 5]: 5057 cells, 994.359 cm³ deficit, accepted, 1 hulls.
- #2 at [60, 36]: 2277 cells, 323.571 cm³ deficit, accepted, 1 hulls.
- #3 at [60, 184]: 151 cells, 15.944 cm³ deficit, accepted, 1 hulls.
- #4 at [60, 192]: 4058 cells, 953.080 cm³ deficit, accepted, 2 hulls.
- #5 at [144, 174]: 8 cells, 0.803 cm³ deficit, no 3x3, 0 hulls.
- #6 at [177, 50]: 5707 cells, 1204.834 cm³ deficit, accepted, 2 hulls.
- #7 at [190, 195]: 192 cells, 22.443 cm³ deficit, accepted, 1 hulls.
- #8 at [216, 21]: 113 cells, 12.761 cm³ deficit, accepted, 1 hulls.
- #9 at [231, 13]: 17 cells, 8.463 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b071j7q379`. Separate package, not an alias.
