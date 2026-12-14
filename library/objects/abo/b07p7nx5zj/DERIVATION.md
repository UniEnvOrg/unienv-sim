# ABO B07P7NX5ZJ: tan accent chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 23 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 10.0014011 of 10.0014011 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/15 patches, 9 hulls; skipped 38 without a hit and 47 with d>80 mm. Before {'missing': 38, 'short_cells': 15919, 'max_short_mm': 309.4469, 'phantom_cells': 1077, 'max_phantom_mm': 20.9584}; after {'missing': 38, 'short_cells': 104, 'max_short_mm': 309.4469, 'phantom_cells': 1941, 'max_phantom_mm': 22.8741}.

- #1 at [72, 4]: 10 cells, 1.065 cm³ deficit, no 3x3, 0 hulls.
- #2 at [73, 203]: 293 cells, 75.587 cm³ deficit, accepted, 1 hulls.
- #3 at [76, 2]: 14522 cells, 3949.059 cm³ deficit, accepted, 5 hulls.
- #4 at [77, 55]: 11 cells, 1.305 cm³ deficit, no 3x3, 0 hulls.
- #5 at [78, 44]: 89 cells, 19.200 cm³ deficit, accepted, 1 hulls.
- #6 at [94, 197]: 26 cells, 3.319 cm³ deficit, no 3x3, 0 hulls.
- #7 at [117, 5]: 213 cells, 52.500 cm³ deficit, accepted, 1 hulls.
- #8 at [127, 203]: 3 cells, 0.331 cm³ deficit, no 3x3, 0 hulls.
- #9 at [135, 54]: 7 cells, 1.143 cm³ deficit, no 3x3, 0 hulls.
- #10 at [135, 204]: 3 cells, 0.335 cm³ deficit, no 3x3, 0 hulls.
- #11 at [146, 47]: 2 cells, 0.201 cm³ deficit, no 3x3, 0 hulls.
- #12 at [146, 247]: 1 cells, 0.147 cm³ deficit, no 3x3, 0 hulls.
- #13 at [147, 53]: 1 cells, 0.131 cm³ deficit, no 3x3, 0 hulls.
- #14 at [155, 226]: 690 cells, 202.516 cm³ deficit, accepted, 1 hulls.
- #15 at [158, 9]: 1 cells, 0.271 cm³ deficit, no 3x3, 0 hulls.
back: 0/5 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 47, 'max_short_mm': 40.5399, 'phantom_cells': 77, 'max_phantom_mm': 21.7996}; after {'missing': 0, 'short_cells': 47, 'max_short_mm': 40.5399, 'phantom_cells': 77, 'max_phantom_mm': 21.7996}.

- #1 at [229, 123]: 15 cells, 2.086 cm³ deficit, no 3x3, 0 hulls.
- #2 at [231, 168]: 24 cells, 7.794 cm³ deficit, no 3x3, 0 hulls.
- #3 at [244, 122]: 1 cells, 0.110 cm³ deficit, no 3x3, 0 hulls.
- #4 at [244, 165]: 3 cells, 1.404 cm³ deficit, no 3x3, 0 hulls.
- #5 at [245, 159]: 4 cells, 2.556 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07p5lp5mc`. Separate package, not an alias.
