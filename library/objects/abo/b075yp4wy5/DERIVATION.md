# ABO B075YP4WY5: brown dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 71 → 11. Baseline covered scan area 1.2427597 of 1.2427597 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,156,1,28,28,2,0.5371315407499998,71,71,no_gain
fine0,161,1,28,28,2,0.5604850859999998,71,43,keep
fine0,191,1,29,49,1,-0.052671077999999996,43,11,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 50 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/28 patches, 4 hulls; skipped 10 without a hit and 0 with d>80 mm. Before {'missing': 10, 'short_cells': 528, 'max_short_mm': 13.3594, 'phantom_cells': 2945, 'max_phantom_mm': 128.4618}; after {'missing': 10, 'short_cells': 92, 'max_short_mm': 13.3594, 'phantom_cells': 2945, 'max_phantom_mm': 128.4618}.

- #1 at [51, 10]: 2 cells, 0.305 cm³ deficit, no 3x3, 0 hulls.
- #2 at [53, 9]: 2 cells, 0.382 cm³ deficit, no 3x3, 0 hulls.
- #3 at [55, 8]: 2 cells, 0.446 cm³ deficit, no 3x3, 0 hulls.
- #4 at [57, 6]: 6 cells, 1.361 cm³ deficit, no 3x3, 0 hulls.
- #5 at [58, 98]: 2 cells, 0.240 cm³ deficit, no 3x3, 0 hulls.
- #6 at [61, 99]: 2 cells, 0.246 cm³ deficit, no 3x3, 0 hulls.
- #7 at [62, 3]: 12 cells, 2.075 cm³ deficit, no 3x3, 0 hulls.
- #8 at [63, 100]: 3 cells, 0.399 cm³ deficit, no 3x3, 0 hulls.
- #9 at [66, 101]: 2 cells, 0.278 cm³ deficit, no 3x3, 0 hulls.
- #10 at [68, 97]: 3 cells, 0.346 cm³ deficit, no 3x3, 0 hulls.
- #11 at [68, 100]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #12 at [69, 102]: 1 cells, 0.120 cm³ deficit, no 3x3, 0 hulls.
- #13 at [70, 2]: 1 cells, 0.143 cm³ deficit, no 3x3, 0 hulls.
- #14 at [74, 104]: 1 cells, 0.192 cm³ deficit, no 3x3, 0 hulls.
- #15 at [75, 9]: 24 cells, 2.585 cm³ deficit, accepted, 1 hulls.
- #16 at [82, 2]: 311 cells, 56.798 cm³ deficit, accepted, 1 hulls.
- #17 at [82, 95]: 84 cells, 10.668 cm³ deficit, accepted, 1 hulls.
- #18 at [85, 0]: 1 cells, 0.130 cm³ deficit, no 3x3, 0 hulls.
- #19 at [114, 7]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #20 at [116, 92]: 17 cells, 2.247 cm³ deficit, accepted, 1 hulls.
- #21 at [118, 9]: 4 cells, 0.478 cm³ deficit, no 3x3, 0 hulls.
- #22 at [120, 12]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #23 at [123, 21]: 3 cells, 0.324 cm³ deficit, no 3x3, 0 hulls.
- #24 at [124, 84]: 3 cells, 0.523 cm³ deficit, no 3x3, 0 hulls.
- #25 at [125, 78]: 6 cells, 0.972 cm³ deficit, no 3x3, 0 hulls.
- #26 at [126, 58]: 28 cells, 4.344 cm³ deficit, no 3x3, 0 hulls.
- #27 at [127, 34]: 4 cells, 0.525 cm³ deficit, no 3x3, 0 hulls.
- #28 at [127, 41]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
back: 3/14 patches, 4 hulls; skipped 14 without a hit and 0 with d>80 mm. Before {'missing': 14, 'short_cells': 410, 'max_short_mm': 26.2277, 'phantom_cells': 2549, 'max_phantom_mm': 29.6738}; after {'missing': 14, 'short_cells': 62, 'max_short_mm': 23.8864, 'phantom_cells': 2549, 'max_phantom_mm': 29.6738}.

- #1 at [8, 155]: 166 cells, 40.833 cm³ deficit, accepted, 2 hulls.
- #2 at [36, 173]: 51 cells, 7.519 cm³ deficit, accepted, 1 hulls.
- #3 at [42, 126]: 9 cells, 0.977 cm³ deficit, no 3x3, 0 hulls.
- #4 at [42, 132]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [42, 133]: 6 cells, 0.721 cm³ deficit, no 3x3, 0 hulls.
- #6 at [42, 137]: 131 cells, 21.184 cm³ deficit, accepted, 1 hulls.
- #7 at [44, 184]: 1 cells, 0.100 cm³ deficit, no 3x3, 0 hulls.
- #8 at [46, 185]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #9 at [65, 184]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #10 at [67, 183]: 5 cells, 0.649 cm³ deficit, no 3x3, 0 hulls.
- #11 at [72, 173]: 30 cells, 7.604 cm³ deficit, no 3x3, 0 hulls.
- #12 at [88, 172]: 1 cells, 0.294 cm³ deficit, no 3x3, 0 hulls.
- #13 at [89, 171]: 1 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #14 at [92, 159]: 6 cells, 0.635 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075yp336c`. Separate package, not an alias.
