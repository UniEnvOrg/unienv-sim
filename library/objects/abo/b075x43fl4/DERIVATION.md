# ABO B075X43FL4: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 2 → 2. Baseline covered scan area 13.5971014 of 13.6431008 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/24 patches, 4 hulls; skipped 40 without a hit and 4 with d>80 mm. Before {'missing': 40, 'short_cells': 17186, 'max_short_mm': 275.7666, 'phantom_cells': 1089, 'max_phantom_mm': 14.0268}; after {'missing': 40, 'short_cells': 4275, 'max_short_mm': 275.7666, 'phantom_cells': 1089, 'max_phantom_mm': 14.0268}.

- #1 at [68, 163]: 2 cells, 1.661 cm³ deficit, no 3x3, 0 hulls.
- #2 at [74, 162]: 2 cells, 0.302 cm³ deficit, no 3x3, 0 hulls.
- #3 at [75, 25]: 5 cells, 0.556 cm³ deficit, no 3x3, 0 hulls.
- #4 at [75, 31]: 4 cells, 0.513 cm³ deficit, no 3x3, 0 hulls.
- #5 at [75, 159]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #6 at [76, 35]: 3 cells, 0.399 cm³ deficit, no 3x3, 0 hulls.
- #7 at [76, 43]: 2 cells, 0.209 cm³ deficit, no 3x3, 0 hulls.
- #8 at [76, 287]: 1 cells, 0.159 cm³ deficit, no 3x3, 0 hulls.
- #9 at [77, 25]: 1024 cells, 177.453 cm³ deficit, remaining budget, 0 hulls.
- #10 at [77, 66]: 4836 cells, 779.522 cm³ deficit, accepted, 1 hulls.
- #11 at [77, 171]: 3 cells, 0.361 cm³ deficit, no 3x3, 0 hulls.
- #12 at [78, 170]: 721 cells, 110.990 cm³ deficit, remaining budget, 0 hulls.
- #13 at [78, 279]: 2 cells, 0.222 cm³ deficit, no 3x3, 0 hulls.
- #14 at [79, 201]: 2352 cells, 355.578 cm³ deficit, accepted, 1 hulls.
- #15 at [81, 215]: 2 cells, 0.217 cm³ deficit, no 3x3, 0 hulls.
- #16 at [87, 235]: 2368 cells, 373.877 cm³ deficit, accepted, 1 hulls.
- #17 at [132, 40]: 3355 cells, 579.852 cm³ deficit, accepted, 1 hulls.
- #18 at [144, 184]: 2217 cells, 289.580 cm³ deficit, remaining budget, 0 hulls.
- #19 at [156, 27]: 245 cells, 29.495 cm³ deficit, remaining budget, 0 hulls.
- #20 at [199, 162]: 26 cells, 11.000 cm³ deficit, remaining budget, 0 hulls.
- #21 at [201, 156]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #22 at [202, 292]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #23 at [203, 23]: 7 cells, 2.183 cm³ deficit, no 3x3, 0 hulls.
- #24 at [209, 151]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
back: 2/7 patches, 12 hulls; skipped 32 without a hit and 1 with d>80 mm. Before {'missing': 32, 'short_cells': 6967, 'max_short_mm': 118.1541, 'phantom_cells': 160, 'max_phantom_mm': 54.4349}; after {'missing': 32, 'short_cells': 476, 'max_short_mm': 118.1541, 'phantom_cells': 160, 'max_phantom_mm': 54.4349}.

- #1 at [24, 172]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #2 at [27, 127]: 3825 cells, 1128.544 cm³ deficit, accepted, 4 hulls.
- #3 at [110, 197]: 4 cells, 0.421 cm³ deficit, no 3x3, 0 hulls.
- #4 at [164, 129]: 28 cells, 15.546 cm³ deficit, no 3x3, 0 hulls.
- #5 at [164, 129]: 2666 cells, 722.088 cm³ deficit, accepted, 8 hulls.
- #6 at [165, 158]: 6 cells, 1.067 cm³ deficit, no 3x3, 0 hulls.
- #7 at [273, 138]: 436 cells, 78.627 cm³ deficit, remaining budget, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 2 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
