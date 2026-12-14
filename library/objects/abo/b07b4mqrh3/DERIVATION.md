# ABO B07B4MQRH3: white upholstered sofa

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

43 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 43 → 43 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 16.0203730 of 16.0203730 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 43 unchanged existing pieces + 21 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/12 patches, 15 hulls; skipped 0 without a hit and 217 with d>80 mm. Before {'missing': 0, 'short_cells': 34463, 'max_short_mm': 248.8561, 'phantom_cells': 0, 'max_phantom_mm': 1.1086}; after {'missing': 0, 'short_cells': 8801, 'max_short_mm': 248.8561, 'phantom_cells': 0, 'max_phantom_mm': 3.6813}.

- #1 at [70, 237]: 1 cells, 0.982 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 24]: 25616 cells, 6282.102 cm³ deficit, accepted, 15 hulls.
- #3 at [75, 269]: 8215 cells, 2087.215 cm³ deficit, remaining budget, 0 hulls.
- #4 at [121, 293]: 232 cells, 25.416 cm³ deficit, remaining budget, 0 hulls.
- #5 at [125, 271]: 133 cells, 15.134 cm³ deficit, remaining budget, 0 hulls.
- #6 at [167, 222]: 19 cells, 2.003 cm³ deficit, remaining budget, 0 hulls.
- #7 at [172, 449]: 4 cells, 0.417 cm³ deficit, no 3x3, 0 hulls.
- #8 at [177, 405]: 16 cells, 1.671 cm³ deficit, no 3x3, 0 hulls.
- #9 at [180, 449]: 3 cells, 1.934 cm³ deficit, no 3x3, 0 hulls.
- #10 at [185, 28]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #11 at [186, 33]: 3 cells, 0.504 cm³ deficit, no 3x3, 0 hulls.
- #12 at [186, 254]: 3 cells, 3.029 cm³ deficit, no 3x3, 0 hulls.
back: 1/8 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 12955, 'max_short_mm': 62.174, 'phantom_cells': 25, 'max_phantom_mm': 111.3366}; after {'missing': 0, 'short_cells': 111, 'max_short_mm': 11.7671, 'phantom_cells': 25, 'max_phantom_mm': 111.3366}.

- #1 at [23, 123]: 12844 cells, 3949.794 cm³ deficit, accepted, 6 hulls.
- #2 at [26, 187]: 2 cells, 0.240 cm³ deficit, no 3x3, 0 hulls.
- #3 at [29, 186]: 45 cells, 9.298 cm³ deficit, no 3x3, 0 hulls.
- #4 at [63, 187]: 2 cells, 0.214 cm³ deficit, no 3x3, 0 hulls.
- #5 at [179, 190]: 17 cells, 2.704 cm³ deficit, no 3x3, 0 hulls.
- #6 at [206, 191]: 20 cells, 3.313 cm³ deficit, no 3x3, 0 hulls.
- #7 at [435, 184]: 23 cells, 2.733 cm³ deficit, remaining budget, 0 hulls.
- #8 at [447, 185]: 2 cells, 0.203 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4czryr`. Separate package, not an alias.
