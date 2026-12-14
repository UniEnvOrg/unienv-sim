# ABO B07PC11SF6: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 6 → 6. Baseline covered scan area 14.8639366 of 14.8639366 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 9 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/16 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 444, 'max_short_mm': 33.2563, 'phantom_cells': 7896, 'max_phantom_mm': 18.7657}; after {'missing': 0, 'short_cells': 86, 'max_short_mm': 33.2563, 'phantom_cells': 7896, 'max_phantom_mm': 18.7657}.

- #1 at [68, 219]: 2 cells, 1.653 cm³ deficit, no 3x3, 0 hulls.
- #2 at [71, 216]: 1 cells, 0.109 cm³ deficit, no 3x3, 0 hulls.
- #3 at [71, 222]: 1 cells, 0.105 cm³ deficit, no 3x3, 0 hulls.
- #4 at [73, 211]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #5 at [81, 68]: 169 cells, 21.940 cm³ deficit, accepted, 1 hulls.
- #6 at [82, 101]: 110 cells, 13.439 cm³ deficit, accepted, 1 hulls.
- #7 at [83, 135]: 66 cells, 7.456 cm³ deficit, accepted, 1 hulls.
- #8 at [85, 169]: 13 cells, 1.365 cm³ deficit, accepted, 1 hulls.
- #9 at [90, 170]: 3 cells, 0.308 cm³ deficit, no 3x3, 0 hulls.
- #10 at [179, 212]: 7 cells, 0.786 cm³ deficit, no 3x3, 0 hulls.
- #11 at [179, 220]: 9 cells, 1.017 cm³ deficit, no 3x3, 0 hulls.
- #12 at [179, 245]: 12 cells, 1.286 cm³ deficit, no 3x3, 0 hulls.
- #13 at [179, 275]: 18 cells, 2.096 cm³ deficit, no 3x3, 0 hulls.
- #14 at [179, 311]: 12 cells, 1.270 cm³ deficit, no 3x3, 0 hulls.
- #15 at [179, 340]: 14 cells, 1.573 cm³ deficit, no 3x3, 0 hulls.
- #16 at [179, 372]: 6 cells, 0.669 cm³ deficit, no 3x3, 0 hulls.
back: 2/5 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 9585, 'max_short_mm': 44.7089, 'phantom_cells': 6, 'max_phantom_mm': 4.8904}; after {'missing': 0, 'short_cells': 9, 'max_short_mm': 39.7438, 'phantom_cells': 18, 'max_phantom_mm': 6.6378}.

- #1 at [59, 93]: 4838 cells, 1300.525 cm³ deficit, accepted, 2 hulls.
- #2 at [218, 139]: 6 cells, 0.944 cm³ deficit, no 3x3, 0 hulls.
- #3 at [220, 94]: 4735 cells, 1297.715 cm³ deficit, accepted, 3 hulls.
- #4 at [221, 145]: 1 cells, 0.994 cm³ deficit, no 3x3, 0 hulls.
- #5 at [223, 143]: 5 cells, 0.603 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 6 residual horizontal events. Final proxy: 57 convex pieces. No motion or articulation claimed.
