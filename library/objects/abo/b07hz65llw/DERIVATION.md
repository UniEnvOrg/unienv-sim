# ABO B07HZ65LLW: charcoal sleeper chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 13 → 13. Baseline covered scan area 10.2300824 of 10.2307592 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/12 patches, 5 hulls; skipped 0 without a hit and 18 with d>80 mm. Before {'missing': 0, 'short_cells': 12692, 'max_short_mm': 161.4076, 'phantom_cells': 192, 'max_phantom_mm': 241.2121}; after {'missing': 0, 'short_cells': 167, 'max_short_mm': 161.4076, 'phantom_cells': 192, 'max_phantom_mm': 241.2121}.

- #1 at [65, 52]: 12526 cells, 2242.626 cm³ deficit, accepted, 5 hulls.
- #2 at [115, 58]: 1 cells, 0.134 cm³ deficit, no 3x3, 0 hulls.
- #3 at [116, 43]: 13 cells, 1.517 cm³ deficit, no 3x3, 0 hulls.
- #4 at [137, 44]: 35 cells, 3.589 cm³ deficit, no 3x3, 0 hulls.
- #5 at [146, 38]: 30 cells, 11.030 cm³ deficit, no 3x3, 0 hulls.
- #6 at [165, 40]: 17 cells, 4.749 cm³ deficit, no 3x3, 0 hulls.
- #7 at [191, 214]: 6 cells, 0.670 cm³ deficit, no 3x3, 0 hulls.
- #8 at [192, 60]: 14 cells, 3.506 cm³ deficit, no 3x3, 0 hulls.
- #9 at [192, 196]: 4 cells, 0.444 cm³ deficit, no 3x3, 0 hulls.
- #10 at [193, 77]: 19 cells, 7.886 cm³ deficit, no 3x3, 0 hulls.
- #11 at [193, 174]: 8 cells, 4.531 cm³ deficit, no 3x3, 0 hulls.
- #12 at [194, 117]: 1 cells, 0.709 cm³ deficit, no 3x3, 0 hulls.
back: 3/5 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1485, 'max_short_mm': 21.3473, 'phantom_cells': 88, 'max_phantom_mm': 196.1996}; after {'missing': 0, 'short_cells': 5, 'max_short_mm': 9.0854, 'phantom_cells': 88, 'max_phantom_mm': 196.1996}.

- #1 at [86, 181]: 4 cells, 0.660 cm³ deficit, no 3x3, 0 hulls.
- #2 at [102, 169]: 926 cells, 337.356 cm³ deficit, accepted, 1 hulls.
- #3 at [123, 128]: 530 cells, 64.387 cm³ deficit, accepted, 1 hulls.
- #4 at [158, 144]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #5 at [169, 181]: 24 cells, 3.520 cm³ deficit, accepted, 1 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hz7k2tz`. Separate package, not an alias.
