# ABO B075X4JB18: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 15 → 15 (budget 64). Lost through-rays and signed premature hits: 18 → 18. Baseline covered scan area 2.8948590 of 2.8948590 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 15 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/6 patches, 4 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1105, 'max_short_mm': 15.0758, 'phantom_cells': 10696, 'max_phantom_mm': 12.4548}; after {'missing': 0, 'short_cells': 90, 'max_short_mm': 5.6293, 'phantom_cells': 10696, 'max_phantom_mm': 12.4548}.

- #1 at [51, 3]: 201 cells, 24.830 cm³ deficit, accepted, 1 hulls.
- #2 at [51, 120]: 408 cells, 49.155 cm³ deficit, accepted, 1 hulls.
- #3 at [51, 191]: 76 cells, 9.064 cm³ deficit, no 3x3, 0 hulls.
- #4 at [124, 3]: 142 cells, 21.017 cm³ deficit, accepted, 1 hulls.
- #5 at [196, 6]: 264 cells, 55.944 cm³ deficit, accepted, 1 hulls.
- #6 at [198, 172]: 14 cells, 1.575 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 18 residual horizontal events. Final proxy: 19 convex pieces. No motion or articulation claimed.
