# ABO B082QCWRTW: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 2 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.1398359 of 1.1398359 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z late 122.50 cm² (6.300%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 622, "before": 775, "decision": "add", "index": 2, "source_area_m2": 0.009555491203180307, "source_faces": 116, "view": "-z"}
{"after": 473, "before": 622, "decision": "add", "index": 3, "source_area_m2": 0.008100030444869379, "source_faces": 97, "view": "-z"}
{"after": 343, "before": 473, "decision": "add", "index": 4, "source_area_m2": 0.006386467757836663, "source_faces": 80, "view": "-z"}
{"after": 311, "before": 343, "decision": "add", "index": 5, "source_area_m2": 0.0015735523185172883, "source_faces": 19, "view": "-z"}
{"after": 282, "before": 311, "decision": "add", "index": 6, "source_area_m2": 0.001513112989774614, "source_faces": 18, "view": "-z"}
{"after": 271, "before": 282, "decision": "add", "index": 7, "source_area_m2": 0.0009552204623668025, "source_faces": 9, "view": "-z"}
{"after": 261, "before": 271, "decision": "add", "index": 8, "source_area_m2": 0.0008521891637491797, "source_faces": 8, "view": "-z"}
{"after": 254, "before": 261, "decision": "add", "index": 9, "source_area_m2": 0.000527181600647014, "source_faces": 5, "view": "-z"}
{"after": 248, "before": 254, "decision": "add", "index": 10, "source_area_m2": 0.00043442331999572905, "source_faces": 4, "view": "-z"}
{"after": 244, "before": 248, "decision": "add", "index": 11, "source_area_m2": 0.0004157293980029374, "source_faces": 4, "view": "-z"}
{"after": 239, "before": 244, "decision": "add", "index": 12, "source_area_m2": 0.0003706433149314168, "source_faces": 4, "view": "-z"}
{"after": 235, "before": 239, "decision": "add", "index": 13, "source_area_m2": 0.00032199332432073945, "source_faces": 3, "view": "-z"}
{"after": 232, "before": 235, "decision": "add", "index": 14, "source_area_m2": 0.0003201834262175668, "source_faces": 3, "view": "-z"}
{"after": 228, "before": 232, "decision": "add", "index": 15, "source_area_m2": 0.00031840676129395314, "source_faces": 3, "view": "-z"}
{"after": 225, "before": 228, "decision": "add", "index": 16, "source_area_m2": 0.00031837174671417364, "source_faces": 3, "view": "-z"}
{"after": 222, "before": 225, "decision": "add", "index": 17, "source_area_m2": 0.00028643851464482586, "source_faces": 3, "view": "-z"}
{"after": 220, "before": 222, "decision": "add", "index": 18, "source_area_m2": 0.00021788942725258563, "source_faces": 2, "view": "-z"}
{"after": 217, "before": 220, "decision": "add", "index": 19, "source_area_m2": 0.0002176957913158172, "source_faces": 2, "view": "-z"}
{"after": 215, "before": 217, "decision": "add", "index": 20, "source_area_m2": 0.0002175968996657118, "source_faces": 2, "view": "-z"}
{"after": 213, "before": 215, "decision": "add", "index": 21, "source_area_m2": 0.000217442236328515, "source_faces": 2, "view": "-z"}
{"after": 211, "before": 213, "decision": "add", "index": 22, "source_area_m2": 0.0002173165846371698, "source_faces": 2, "view": "-z"}
{"after": 209, "before": 211, "decision": "add", "index": 23, "source_area_m2": 0.0002169782090635719, "source_faces": 2, "view": "-z"}
{"after": 207, "before": 209, "decision": "add", "index": 24, "source_area_m2": 0.00021674441635660978, "source_faces": 2, "view": "-z"}
{"after": 205, "before": 207, "decision": "add", "index": 25, "source_area_m2": 0.00021647325585276227, "source_faces": 2, "view": "-z"}
{"after": 203, "before": 205, "decision": "add", "index": 26, "source_area_m2": 0.00021627504266921418, "source_faces": 2, "view": "-z"}
{"after": 201, "before": 203, "decision": "add", "index": 27, "source_area_m2": 0.00021625591909897702, "source_faces": 2, "view": "-z"}
{"after": 199, "before": 201, "decision": "add", "index": 28, "source_area_m2": 0.0002154269459986075, "source_faces": 2, "view": "-z"}
{"after": 197, "before": 199, "decision": "add", "index": 29, "source_area_m2": 0.00021508645345674158, "source_faces": 2, "view": "-z"}
{"after": 195, "before": 197, "decision": "add", "index": 30, "source_area_m2": 0.00021508194912796898, "source_faces": 2, "view": "-z"}
{"after": 193, "before": 195, "decision": "add", "index": 31, "source_area_m2": 0.0002138057866905223, "source_faces": 2, "view": "-z"}
{"after": 191, "before": 193, "decision": "add", "index": 32, "source_area_m2": 0.00021373045728948745, "source_faces": 2, "view": "-z"}
{"after": 188, "before": 191, "decision": "add", "index": 33, "source_area_m2": 0.00021325789174203024, "source_faces": 2, "view": "-z"}
{"after": 186, "before": 188, "decision": "add", "index": 34, "source_area_m2": 0.00021277814618363855, "source_faces": 2, "view": "-z"}
{"after": 184, "before": 186, "decision": "add", "index": 35, "source_area_m2": 0.00021222635977332104, "source_faces": 2, "view": "-z"}
{"after": 182, "before": 184, "decision": "add", "index": 36, "source_area_m2": 0.00021181691105131228, "source_faces": 2, "view": "-z"}
{"after": 180, "before": 182, "decision": "add", "index": 37, "source_area_m2": 0.00021150051804886953, "source_faces": 2, "view": "-z"}
{"after": 177, "before": 180, "decision": "add", "index": 38, "source_area_m2": 0.0002113277162434535, "source_faces": 2, "view": "-z"}
{"after": 175, "before": 177, "decision": "add", "index": 39, "source_area_m2": 0.00021002834858095318, "source_faces": 2, "view": "-z"}
{"after": 173, "before": 175, "decision": "add", "index": 40, "source_area_m2": 0.00021001045166635672, "source_faces": 2, "view": "-z"}
{"after": 171, "before": 173, "decision": "add", "index": 41, "source_area_m2": 0.00020895410631242313, "source_faces": 2, "view": "-z"}
{"after": 169, "before": 171, "decision": "add", "index": 42, "source_area_m2": 0.00020825800733697978, "source_faces": 2, "view": "-z"}
{"after": 167, "before": 169, "decision": "add", "index": 43, "source_area_m2": 0.00020785731569690076, "source_faces": 2, "view": "-z"}
{"after": 165, "before": 167, "decision": "add", "index": 44, "source_area_m2": 0.00020508268577718573, "source_faces": 2, "view": "-z"}
{"after": 163, "before": 165, "decision": "add", "index": 45, "source_area_m2": 0.00019292390067723604, "source_faces": 2, "view": "-z"}
{"after": 162, "before": 163, "decision": "add", "index": 46, "source_area_m2": 0.00010920868252712235, "source_faces": 1, "view": "-z"}
{"after": 161, "before": 162, "decision": "add", "index": 47, "source_area_m2": 0.00010906142055481827, "source_faces": 1, "view": "-z"}
{"after": 160, "before": 161, "decision": "add", "index": 48, "source_area_m2": 0.00010897315199194376, "source_faces": 1, "view": "-z"}
{"after": 159, "before": 160, "decision": "add", "index": 49, "source_area_m2": 0.00010894768355604616, "source_faces": 1, "view": "-z"}
{"after": 158, "before": 159, "decision": "add", "index": 50, "source_area_m2": 0.00010880156227807643, "source_faces": 1, "view": "-z"}
{"after": 157, "before": 158, "decision": "add", "index": 51, "source_area_m2": 0.00010879458532648025, "source_faces": 1, "view": "-z"}
{"after": 156, "before": 157, "decision": "add", "index": 52, "source_area_m2": 0.00010874101220346516, "source_faces": 1, "view": "-z"}
{"after": 155, "before": 156, "decision": "add", "index": 53, "source_area_m2": 0.00010866840739426777, "source_faces": 1, "view": "-z"}
{"after": 154, "before": 155, "decision": "add", "index": 54, "source_area_m2": 0.00010866249340199427, "source_faces": 1, "view": "-z"}
{"after": 153, "before": 154, "decision": "add", "index": 55, "source_area_m2": 0.00010864738232241687, "source_faces": 1, "view": "-z"}
{"after": 152, "before": 153, "decision": "add", "index": 56, "source_area_m2": 0.00010861796368019632, "source_faces": 1, "view": "-z"}
{"after": 151, "before": 152, "decision": "add", "index": 57, "source_area_m2": 0.00010861230366444539, "source_faces": 1, "view": "-z"}
{"after": 150, "before": 151, "decision": "add", "index": 58, "source_area_m2": 0.00010853427150546339, "source_faces": 1, "view": "-z"}
{"after": 149, "before": 150, "decision": "add", "index": 59, "source_area_m2": 0.00010852127339328414, "source_faces": 1, "view": "-z"}
{"after": 148, "before": 149, "decision": "add", "index": 60, "source_area_m2": 0.00010851665058429067, "source_faces": 1, "view": "-z"}
{"after": 147, "before": 148, "decision": "add", "index": 61, "source_area_m2": 0.00010851662580823282, "source_faces": 1, "view": "-z"}
{"after": 146, "before": 147, "decision": "add", "index": 62, "source_area_m2": 0.00010850975950082256, "source_faces": 1, "view": "-z"}
{"after": 145, "before": 146, "decision": "add", "index": 63, "source_area_m2": 0.00010850192870383685, "source_faces": 1, "view": "-z"}
```


## seat-v1/A6 deficit fills; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/2 patches, 0 hulls; skipped 13 without a hit and 123 with d>80 mm. Before {'missing': 13, 'short_cells': 1019, 'max_short_mm': 360.1761, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 13, 'short_cells': 1019, 'max_short_mm': 360.1761, 'phantom_cells': 0, 'max_phantom_mm': 0}.

- #1 at [25, 1]: 890 cells, 385.523 cm³ deficit, remaining budget, 0 hulls.
- #2 at [45, 9]: 6 cells, 0.611 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 0 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
