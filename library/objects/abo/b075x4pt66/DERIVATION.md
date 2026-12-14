# ABO B075X4PT66: sofa

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 48 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 18.6609830 of 18.7003441 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 48 unchanged existing pieces + 16 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 10/34 patches, 12 hulls; skipped 41 without a hit and 9 with d>80 mm. Before {'missing': 41, 'short_cells': 28145, 'max_short_mm': 305.8141, 'phantom_cells': 1118, 'max_phantom_mm': 27.8556}; after {'missing': 41, 'short_cells': 592, 'max_short_mm': 305.8141, 'phantom_cells': 1125, 'max_phantom_mm': 27.8556}.

- #1 at [66, 161]: 2 cells, 0.697 cm³ deficit, no 3x3, 0 hulls.
- #2 at [67, 290]: 1 cells, 0.295 cm³ deficit, no 3x3, 0 hulls.
- #3 at [73, 158]: 920 cells, 164.466 cm³ deficit, accepted, 2 hulls.
- #4 at [73, 291]: 1 cells, 0.186 cm³ deficit, no 3x3, 0 hulls.
- #5 at [74, 163]: 1 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #6 at [74, 292]: 881 cells, 152.638 cm³ deficit, accepted, 2 hulls.
- #7 at [75, 29]: 2 cells, 0.218 cm³ deficit, no 3x3, 0 hulls.
- #8 at [75, 165]: 5 cells, 0.657 cm³ deficit, no 3x3, 0 hulls.
- #9 at [75, 285]: 1 cells, 0.180 cm³ deficit, no 3x3, 0 hulls.
- #10 at [76, 31]: 4 cells, 0.555 cm³ deficit, no 3x3, 0 hulls.
- #11 at [76, 281]: 1 cells, 0.119 cm³ deficit, no 3x3, 0 hulls.
- #12 at [76, 298]: 6 cells, 0.802 cm³ deficit, no 3x3, 0 hulls.
- #13 at [76, 413]: 3 cells, 0.420 cm³ deficit, no 3x3, 0 hulls.
- #14 at [77, 24]: 1009 cells, 175.963 cm³ deficit, accepted, 1 hulls.
- #15 at [77, 64]: 2443 cells, 384.315 cm³ deficit, accepted, 1 hulls.
- #16 at [77, 169]: 6 cells, 0.725 cm³ deficit, no 3x3, 0 hulls.
- #17 at [77, 276]: 5 cells, 0.640 cm³ deficit, no 3x3, 0 hulls.
- #18 at [77, 311]: 8484 cells, 1445.971 cm³ deficit, accepted, 1 hulls.
- #19 at [78, 191]: 2597 cells, 425.708 cm³ deficit, accepted, 1 hulls.
- #20 at [87, 114]: 2245 cells, 364.563 cm³ deficit, accepted, 1 hulls.
- #21 at [87, 234]: 2356 cells, 372.930 cm³ deficit, accepted, 1 hulls.
- #22 at [132, 37]: 4129 cells, 738.994 cm³ deficit, accepted, 1 hulls.
- #23 at [144, 178]: 2482 cells, 355.373 cm³ deficit, accepted, 1 hulls.
- #24 at [150, 23]: 412 cells, 57.604 cm³ deficit, remaining budget, 0 hulls.
- #25 at [166, 424]: 66 cells, 22.441 cm³ deficit, no 3x3, 0 hulls.
- #26 at [190, 154]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #27 at [193, 161]: 27 cells, 5.189 cm³ deficit, no 3x3, 0 hulls.
- #28 at [196, 295]: 24 cells, 7.692 cm³ deficit, no 3x3, 0 hulls.
- #29 at [200, 155]: 5 cells, 0.513 cm³ deficit, no 3x3, 0 hulls.
- #30 at [201, 20]: 6 cells, 4.175 cm³ deficit, no 3x3, 0 hulls.
- #31 at [202, 290]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.
- #32 at [208, 160]: 3 cells, 0.340 cm³ deficit, no 3x3, 0 hulls.
- #33 at [212, 150]: 3 cells, 0.322 cm³ deficit, no 3x3, 0 hulls.
- #34 at [213, 128]: 4 cells, 0.517 cm³ deficit, no 3x3, 0 hulls.
back: 3/11 patches, 4 hulls; skipped 37 without a hit and 4 with d>80 mm. Before {'missing': 37, 'short_cells': 10117, 'max_short_mm': 87.7184, 'phantom_cells': 350, 'max_phantom_mm': 156.9028}; after {'missing': 37, 'short_cells': 844, 'max_short_mm': 87.7184, 'phantom_cells': 350, 'max_phantom_mm': 156.9028}.

- #1 at [22, 171]: 2 cells, 0.213 cm³ deficit, no 3x3, 0 hulls.
- #2 at [26, 132]: 3480 cells, 1007.623 cm³ deficit, accepted, 2 hulls.
- #3 at [106, 197]: 13 cells, 1.619 cm³ deficit, no 3x3, 0 hulls.
- #4 at [159, 186]: 5 cells, 6.597 cm³ deficit, no 3x3, 0 hulls.
- #5 at [160, 175]: 8 cells, 4.430 cm³ deficit, no 3x3, 0 hulls.
- #6 at [162, 136]: 2793 cells, 900.365 cm³ deficit, accepted, 1 hulls.
- #7 at [269, 143]: 311 cells, 46.736 cm³ deficit, remaining budget, 0 hulls.
- #8 at [289, 144]: 55 cells, 64.021 cm³ deficit, no 3x3, 0 hulls.
- #9 at [292, 138]: 3000 cells, 995.304 cm³ deficit, accepted, 1 hulls.
- #10 at [293, 194]: 2 cells, 1.198 cm³ deficit, no 3x3, 0 hulls.
- #11 at [405, 140]: 444 cells, 83.965 cm³ deficit, remaining budget, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 5 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
