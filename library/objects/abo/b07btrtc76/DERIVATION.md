# ABO B07BTRTC76: beige dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

30 bounded convex pieces. Connected components subdivided by 22 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 30 → 30 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.6691902 of 1.6691902 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 30 unchanged existing pieces + 25 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/17 patches, 19 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 659, 'max_short_mm': 64.3243, 'phantom_cells': 31, 'max_phantom_mm': 18.2808}; after {'missing': 0, 'short_cells': 53, 'max_short_mm': 23.1141, 'phantom_cells': 32, 'max_phantom_mm': 18.2808}.

- #1 at [44, 21]: 284 cells, 62.333 cm³ deficit, accepted, 12 hulls.
- #2 at [58, 17]: 5 cells, 0.802 cm³ deficit, no 3x3, 0 hulls.
- #3 at [61, 16]: 1 cells, 0.144 cm³ deficit, no 3x3, 0 hulls.
- #4 at [62, 15]: 1 cells, 0.121 cm³ deficit, no 3x3, 0 hulls.
- #5 at [62, 94]: 1 cells, 0.150 cm³ deficit, no 3x3, 0 hulls.
- #6 at [63, 14]: 1 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #7 at [64, 95]: 322 cells, 95.855 cm³ deficit, accepted, 7 hulls.
- #8 at [65, 12]: 4 cells, 0.613 cm³ deficit, no 3x3, 0 hulls.
- #9 at [68, 10]: 4 cells, 0.701 cm³ deficit, no 3x3, 0 hulls.
- #10 at [71, 8]: 4 cells, 0.607 cm³ deficit, no 3x3, 0 hulls.
- #11 at [74, 105]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #12 at [75, 106]: 3 cells, 0.320 cm³ deficit, no 3x3, 0 hulls.
- #13 at [76, 6]: 1 cells, 0.149 cm³ deficit, no 3x3, 0 hulls.
- #14 at [78, 1]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #15 at [78, 4]: 1 cells, 0.138 cm³ deficit, no 3x3, 0 hulls.
- #16 at [79, 1]: 6 cells, 1.561 cm³ deficit, no 3x3, 0 hulls.
- #17 at [105, 2]: 19 cells, 2.583 cm³ deficit, no 3x3, 0 hulls.
back: 3/9 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1879, 'max_short_mm': 18.5321, 'phantom_cells': 171, 'max_phantom_mm': 6.8939}; after {'missing': 0, 'short_cells': 29, 'max_short_mm': 6.9556, 'phantom_cells': 171, 'max_phantom_mm': 6.8939}.

- #1 at [9, 138]: 2 cells, 0.334 cm³ deficit, no 3x3, 0 hulls.
- #2 at [10, 141]: 1300 cells, 280.206 cm³ deficit, accepted, 4 hulls.
- #3 at [52, 108]: 10 cells, 1.056 cm³ deficit, no 3x3, 0 hulls.
- #4 at [64, 138]: 177 cells, 32.021 cm³ deficit, accepted, 1 hulls.
- #5 at [67, 108]: 2 cells, 0.204 cm³ deficit, no 3x3, 0 hulls.
- #6 at [80, 125]: 2 cells, 0.206 cm³ deficit, no 3x3, 0 hulls.
- #7 at [81, 127]: 11 cells, 1.254 cm³ deficit, no 3x3, 0 hulls.
- #8 at [84, 143]: 373 cells, 75.682 cm³ deficit, accepted, 1 hulls.
- #9 at [99, 140]: 2 cells, 0.286 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b7b3zn1`. Separate package, not an alias.
