# ABO B075X2X4ML: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 8 → 8. Baseline covered scan area 7.7111277 of 7.7111277 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 8 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/18 patches, 2 hulls; skipped 26 without a hit and 479 with d>80 mm. Before {'missing': 26, 'short_cells': 21472, 'max_short_mm': 210.7121, 'phantom_cells': 85, 'max_phantom_mm': 222.6858}; after {'missing': 26, 'short_cells': 18594, 'max_short_mm': 210.7121, 'phantom_cells': 118, 'max_phantom_mm': 222.6858}.

- #1 at [62, 76]: 67 cells, 66.471 cm³ deficit, no 3x3, 0 hulls.
- #2 at [62, 150]: 28 cells, 40.868 cm³ deficit, no 3x3, 0 hulls.
- #3 at [62, 181]: 10 cells, 15.157 cm³ deficit, no 3x3, 0 hulls.
- #4 at [62, 256]: 7 cells, 12.170 cm³ deficit, no 3x3, 0 hulls.
- #5 at [63, 27]: 17932 cells, 4278.534 cm³ deficit, remaining budget, 0 hulls.
- #6 at [65, 150]: 2832 cells, 582.996 cm³ deficit, accepted, 1 hulls.
- #7 at [66, 214]: 14 cells, 1.661 cm³ deficit, no 3x3, 0 hulls.
- #8 at [66, 229]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #9 at [66, 256]: 7 cells, 0.740 cm³ deficit, no 3x3, 0 hulls.
- #10 at [68, 147]: 3 cells, 1.422 cm³ deficit, no 3x3, 0 hulls.
- #11 at [154, 162]: 40 cells, 4.366 cm³ deficit, accepted, 1 hulls.
- #12 at [162, 137]: 11 cells, 1.144 cm³ deficit, no 3x3, 0 hulls.
- #13 at [169, 268]: 2 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.
- #14 at [170, 34]: 11 cells, 1.167 cm³ deficit, no 3x3, 0 hulls.
- #15 at [173, 30]: 6 cells, 0.721 cm³ deficit, no 3x3, 0 hulls.
- #16 at [174, 93]: 4 cells, 0.613 cm³ deficit, no 3x3, 0 hulls.
- #17 at [175, 177]: 16 cells, 2.758 cm³ deficit, no 3x3, 0 hulls.
- #18 at [175, 265]: 2 cells, 0.237 cm³ deficit, no 3x3, 0 hulls.
back: 5/6 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 5485, 'max_short_mm': 24.0067, 'phantom_cells': 74, 'max_phantom_mm': 10.3599}; after {'missing': 0, 'short_cells': 11, 'max_short_mm': 5.5611, 'phantom_cells': 74, 'max_phantom_mm': 10.3599}.

- #1 at [22, 126]: 2715 cells, 619.451 cm³ deficit, accepted, 1 hulls.
- #2 at [110, 128]: 612 cells, 104.042 cm³ deficit, accepted, 1 hulls.
- #3 at [146, 152]: 11 cells, 1.338 cm³ deficit, no 3x3, 0 hulls.
- #4 at [146, 167]: 141 cells, 36.274 cm³ deficit, accepted, 2 hulls.
- #5 at [203, 126]: 1627 cells, 309.240 cm³ deficit, accepted, 1 hulls.
- #6 at [204, 163]: 379 cells, 72.184 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 8 residual horizontal events. Final proxy: 56 convex pieces. No motion or articulation claimed.
