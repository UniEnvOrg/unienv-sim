# ABO B07HSF45BX: grey dining chair

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 13 → 13. Baseline covered scan area 1.3964485 of 1.3964486 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.




## seat-v1/A6 calibration only; 48 unchanged existing pieces + 10 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 7/40 patches, 7 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 506, 'max_short_mm': 44.5095, 'phantom_cells': 420, 'max_phantom_mm': 70.1468}; after {'missing': 0, 'short_cells': 143, 'max_short_mm': 11.9896, 'phantom_cells': 420, 'max_phantom_mm': 70.1468}.

- #1 at [32, 49]: 25 cells, 4.499 cm³ deficit, no 3x3, 0 hulls.
- #2 at [33, 39]: 3 cells, 0.488 cm³ deficit, no 3x3, 0 hulls.
- #3 at [33, 44]: 3 cells, 0.309 cm³ deficit, no 3x3, 0 hulls.
- #4 at [34, 28]: 2 cells, 0.311 cm³ deficit, no 3x3, 0 hulls.
- #5 at [34, 72]: 2 cells, 0.316 cm³ deficit, no 3x3, 0 hulls.
- #6 at [35, 26]: 2 cells, 0.320 cm³ deficit, no 3x3, 0 hulls.
- #7 at [35, 74]: 2 cells, 0.325 cm³ deficit, no 3x3, 0 hulls.
- #8 at [36, 25]: 1 cells, 0.149 cm³ deficit, no 3x3, 0 hulls.
- #9 at [36, 33]: 69 cells, 7.646 cm³ deficit, accepted, 1 hulls.
- #10 at [36, 76]: 1 cells, 0.151 cm³ deficit, no 3x3, 0 hulls.
- #11 at [37, 16]: 22 cells, 4.315 cm³ deficit, no 3x3, 0 hulls.
- #12 at [37, 77]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #13 at [39, 16]: 2 cells, 0.232 cm³ deficit, no 3x3, 0 hulls.
- #14 at [48, 5]: 21 cells, 3.910 cm³ deficit, accepted, 1 hulls.
- #15 at [49, 85]: 2 cells, 0.279 cm³ deficit, no 3x3, 0 hulls.
- #16 at [51, 15]: 2 cells, 0.406 cm³ deficit, no 3x3, 0 hulls.
- #17 at [53, 86]: 2 cells, 0.380 cm³ deficit, no 3x3, 0 hulls.
- #18 at [56, 14]: 3 cells, 0.614 cm³ deficit, no 3x3, 0 hulls.
- #19 at [57, 87]: 3 cells, 0.610 cm³ deficit, no 3x3, 0 hulls.
- #20 at [60, 13]: 4 cells, 0.850 cm³ deficit, no 3x3, 0 hulls.
- #21 at [61, 22]: 5 cells, 0.511 cm³ deficit, no 3x3, 0 hulls.
- #22 at [61, 88]: 4 cells, 0.858 cm³ deficit, no 3x3, 0 hulls.
- #23 at [65, 12]: 5 cells, 1.021 cm³ deficit, no 3x3, 0 hulls.
- #24 at [66, 89]: 12 cells, 2.387 cm³ deficit, no 3x3, 0 hulls.
- #25 at [71, 11]: 4 cells, 0.734 cm³ deficit, no 3x3, 0 hulls.
- #26 at [76, 2]: 18 cells, 2.178 cm³ deficit, accepted, 1 hulls.
- #27 at [76, 10]: 4 cells, 0.636 cm³ deficit, no 3x3, 0 hulls.
- #28 at [76, 91]: 5 cells, 0.893 cm³ deficit, no 3x3, 0 hulls.
- #29 at [76, 93]: 18 cells, 2.120 cm³ deficit, accepted, 1 hulls.
- #30 at [81, 9]: 3 cells, 0.467 cm³ deficit, no 3x3, 0 hulls.
- #31 at [82, 92]: 3 cells, 0.551 cm³ deficit, no 3x3, 0 hulls.
- #32 at [85, 8]: 1 cells, 0.142 cm³ deficit, no 3x3, 0 hulls.
- #33 at [86, 7]: 1 cells, 0.154 cm³ deficit, no 3x3, 0 hulls.
- #34 at [86, 93]: 1 cells, 0.116 cm³ deficit, no 3x3, 0 hulls.
- #35 at [87, 95]: 3 cells, 0.520 cm³ deficit, no 3x3, 0 hulls.
- #36 at [98, 99]: 2 cells, 0.247 cm³ deficit, no 3x3, 0 hulls.
- #37 at [102, 2]: 29 cells, 12.010 cm³ deficit, accepted, 1 hulls.
- #38 at [104, 18]: 188 cells, 22.910 cm³ deficit, accepted, 1 hulls.
- #39 at [104, 88]: 20 cells, 2.194 cm³ deficit, accepted, 1 hulls.
- #40 at [107, 11]: 8 cells, 0.833 cm³ deficit, no 3x3, 0 hulls.
back: 3/7 patches, 3 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 579, 'max_short_mm': 11.9238, 'phantom_cells': 1637, 'max_phantom_mm': 27.1989}; after {'missing': 0, 'short_cells': 30, 'max_short_mm': 8.5432, 'phantom_cells': 1637, 'max_phantom_mm': 27.1989}.

- #1 at [11, 150]: 336 cells, 54.915 cm³ deficit, accepted, 1 hulls.
- #2 at [44, 171]: 5 cells, 0.529 cm³ deficit, no 3x3, 0 hulls.
- #3 at [46, 161]: 68 cells, 9.058 cm³ deficit, accepted, 1 hulls.
- #4 at [67, 171]: 15 cells, 2.023 cm³ deficit, no 3x3, 0 hulls.
- #5 at [69, 153]: 145 cells, 20.729 cm³ deficit, accepted, 1 hulls.
- #6 at [81, 173]: 1 cells, 0.214 cm³ deficit, no 3x3, 0 hulls.
- #7 at [83, 171]: 9 cells, 1.221 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hsf19sc`. Separate package, not an alias.
