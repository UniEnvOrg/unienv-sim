# ABO B07THSHB7C: pink dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 32 → 6. Baseline covered scan area 1.4912457 of 1.4955926 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,157,1,18,18,2,0.48874997699999984,32,23,keep
depth+z,8611,early,17,17,0,-0.05380434782608695,2214,880,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 139.90 cm² (6.412%), -y early 107.04 cm² (8.471%), +y early 100.99 cm² (7.992%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.




## seat-v1/A6 calibration only; 50 unchanged existing pieces + 14 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/22 patches, 11 hulls; skipped 13 without a hit and 2 with d>80 mm. Before {'missing': 13, 'short_cells': 393, 'max_short_mm': 379.0209, 'phantom_cells': 1902, 'max_phantom_mm': 123.263}; after {'missing': 13, 'short_cells': 97, 'max_short_mm': 379.0209, 'phantom_cells': 1902, 'max_phantom_mm': 123.263}.

- #1 at [30, 56]: 2 cells, 0.300 cm³ deficit, no 3x3, 0 hulls.
- #2 at [54, 6]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 0]: 2 cells, 0.266 cm³ deficit, no 3x3, 0 hulls.
- #4 at [66, 95]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #5 at [78, 96]: 1 cells, 0.164 cm³ deficit, no 3x3, 0 hulls.
- #6 at [81, 6]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #7 at [82, 46]: 278 cells, 70.536 cm³ deficit, accepted, 10 hulls.
- #8 at [84, 7]: 3 cells, 0.447 cm³ deficit, no 3x3, 0 hulls.
- #9 at [87, 4]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #10 at [88, 5]: 49 cells, 11.418 cm³ deficit, remaining budget, 0 hulls.
- #11 at [90, 90]: 1 cells, 0.125 cm³ deficit, no 3x3, 0 hulls.
- #12 at [92, 21]: 18 cells, 1.847 cm³ deficit, accepted, 1 hulls.
- #13 at [97, 17]: 1 cells, 0.530 cm³ deficit, no 3x3, 0 hulls.
- #14 at [99, 20]: 1 cells, 0.564 cm³ deficit, no 3x3, 0 hulls.
- #15 at [100, 17]: 2 cells, 0.271 cm³ deficit, no 3x3, 0 hulls.
- #16 at [100, 22]: 2 cells, 0.351 cm³ deficit, no 3x3, 0 hulls.
- #17 at [101, 19]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #18 at [101, 24]: 17 cells, 3.603 cm³ deficit, no 3x3, 0 hulls.
- #19 at [106, 30]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #20 at [106, 40]: 6 cells, 0.787 cm³ deficit, no 3x3, 0 hulls.
- #21 at [107, 35]: 1 cells, 0.132 cm³ deficit, no 3x3, 0 hulls.
- #22 at [108, 40]: 1 cells, 0.150 cm³ deficit, no 3x3, 0 hulls.
back: 3/4 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 325, 'max_short_mm': 15.5813, 'phantom_cells': 1054, 'max_phantom_mm': 30.201}; after {'missing': 0, 'short_cells': 38, 'max_short_mm': 6.5462, 'phantom_cells': 1054, 'max_phantom_mm': 30.201}.

- #1 at [16, 147]: 60 cells, 9.075 cm³ deficit, accepted, 1 hulls.
- #2 at [35, 129]: 38 cells, 4.852 cm³ deficit, no 3x3, 0 hulls.
- #3 at [56, 118]: 136 cells, 27.711 cm³ deficit, accepted, 1 hulls.
- #4 at [75, 143]: 91 cells, 22.762 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07qvssy5p`. Separate package, not an alias.
