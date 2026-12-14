# ABO B075X543S4: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

9 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 1 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 8 → 9 (budget 64). Lost through-rays and signed premature hits: 26 → 19. Baseline covered scan area 2.9426345 of 2.9426345 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,63,span,0,0,1,-0.17503997699999999,26,19,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 9 unchanged existing pieces + 5 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/16 patches, 5 hulls; skipped 33 without a hit and 41 with d>80 mm. Before {'missing': 33, 'short_cells': 5000, 'max_short_mm': 159.2911, 'phantom_cells': 0, 'max_phantom_mm': 2.7672}; after {'missing': 33, 'short_cells': 125, 'max_short_mm': 159.2911, 'phantom_cells': 0, 'max_phantom_mm': 2.7672}.

- #1 at [43, 45]: 224 cells, 24.806 cm³ deficit, accepted, 1 hulls.
- #2 at [48, 67]: 2826 cells, 374.687 cm³ deficit, accepted, 1 hulls.
- #3 at [71, 25]: 166 cells, 16.869 cm³ deficit, accepted, 1 hulls.
- #4 at [116, 114]: 18 cells, 26.861 cm³ deficit, no 3x3, 0 hulls.
- #5 at [122, 19]: 378 cells, 39.671 cm³ deficit, accepted, 1 hulls.
- #6 at [141, 112]: 29 cells, 6.246 cm³ deficit, no 3x3, 0 hulls.
- #7 at [143, 4]: 15 cells, 1.709 cm³ deficit, no 3x3, 0 hulls.
- #8 at [150, 14]: 1286 cells, 276.607 cm³ deficit, accepted, 1 hulls.
- #9 at [150, 110]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #10 at [164, 2]: 1 cells, 0.107 cm³ deficit, no 3x3, 0 hulls.
- #11 at [165, 6]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.
- #12 at [167, 3]: 1 cells, 0.254 cm³ deficit, no 3x3, 0 hulls.
- #13 at [168, 4]: 3 cells, 0.411 cm³ deficit, no 3x3, 0 hulls.
- #14 at [169, 109]: 1 cells, 0.328 cm³ deficit, no 3x3, 0 hulls.
- #15 at [171, 60]: 3 cells, 2.876 cm³ deficit, no 3x3, 0 hulls.
- #16 at [171, 75]: 5 cells, 3.649 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 19 residual horizontal events. Final proxy: 14 convex pieces. No motion or articulation claimed.
