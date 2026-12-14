# ABO B07DVSVDTB: brown upholstered sofa

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 34 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 25 → 25. Baseline covered scan area 15.6020048 of 15.6020048 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 489.40 cm² (2.262%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 123, "before": 2674, "decision": "add", "index": 48, "source_area_m2": 0.12930121600824476, "source_faces": 760, "view": "+z"}
{"after": 99, "before": 123, "decision": "add", "index": 49, "source_area_m2": 0.002303050860832464, "source_faces": 17, "view": "+z"}
{"after": 96, "before": 99, "decision": "add", "index": 50, "source_area_m2": 0.0004968584775803797, "source_faces": 3, "view": "+z"}
{"after": 94, "before": 96, "decision": "add", "index": 51, "source_area_m2": 0.00031233840457667414, "source_faces": 2, "view": "+z"}
{"after": 92, "before": 94, "decision": "add", "index": 52, "source_area_m2": 0.0002955998583337616, "source_faces": 2, "view": "+z"}
{"after": 90, "before": 92, "decision": "add", "index": 53, "source_area_m2": 0.0002643374007993128, "source_faces": 2, "view": "+z"}
{"after": 88, "before": 90, "decision": "add", "index": 54, "source_area_m2": 0.00024174624520104018, "source_faces": 2, "view": "+z"}
{"after": 86, "before": 88, "decision": "add", "index": 55, "source_area_m2": 0.00023528058795182496, "source_faces": 2, "view": "+z"}
{"after": 84, "before": 86, "decision": "add", "index": 56, "source_area_m2": 0.00022599989726030016, "source_faces": 1, "view": "+z"}
{"after": 82, "before": 84, "decision": "add", "index": 57, "source_area_m2": 0.00021999733536866084, "source_faces": 2, "view": "+z"}
{"after": 81, "before": 82, "decision": "add", "index": 58, "source_area_m2": 0.0002199502297612127, "source_faces": 1, "view": "+z"}
{"after": 79, "before": 81, "decision": "add", "index": 59, "source_area_m2": 0.0002171621980049723, "source_faces": 1, "view": "+z"}
{"after": 77, "before": 79, "decision": "split", "index": 60, "plane": [1, -0.28396339499999984], "source_area_m2": 0.00021214146165011828, "source_faces": 1, "view": "+z"}
{"after": 77, "before": 79, "decision": "add", "index": 60, "source_area_m2": 0.0002038087928500186, "source_faces": 2, "view": "+z"}
{"after": 75, "before": 77, "decision": "split", "index": 61, "plane": [1, -0.28396339499999984], "source_area_m2": 0.00021214146165011828, "source_faces": 1, "view": "+z"}
{"after": 75, "before": 77, "decision": "add", "index": 61, "source_area_m2": 0.0002000189575764438, "source_faces": 2, "view": "+z"}
{"after": 73, "before": 75, "decision": "split", "index": 62, "plane": [1, -0.28396339499999984], "source_area_m2": 0.00021214146165011828, "source_faces": 1, "view": "+z"}
{"after": 73, "before": 75, "decision": "add", "index": 62, "source_area_m2": 0.00018292237502083838, "source_faces": 1, "view": "+z"}
{"after": 71, "before": 73, "decision": "split", "index": 63, "plane": [1, -0.28396339499999984], "source_area_m2": 0.00021214146165011828, "source_faces": 1, "view": "+z"}
{"after": 72, "before": 73, "decision": "add", "index": 63, "source_area_m2": 0.00017900876416361106, "source_faces": 1, "view": "+z"}
```




## seat-v1/A6 calibration only; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/11 patches, 0 hulls; skipped 4 without a hit and 58 with d>80 mm. Before {'missing': 4, 'short_cells': 21644, 'max_short_mm': 198.0224, 'phantom_cells': 3, 'max_phantom_mm': 4.7265}; after {'missing': 4, 'short_cells': 21644, 'max_short_mm': 198.0224, 'phantom_cells': 3, 'max_phantom_mm': 4.7265}.

- #1 at [73, 199]: 8205 cells, 1392.454 cm³ deficit, remaining budget, 0 hulls.
- #2 at [75, 45]: 250 cells, 93.385 cm³ deficit, remaining budget, 0 hulls.
- #3 at [77, 389]: 270 cells, 86.700 cm³ deficit, remaining budget, 0 hulls.
- #4 at [79, 50]: 7076 cells, 1242.368 cm³ deficit, remaining budget, 0 hulls.
- #5 at [80, 319]: 3670 cells, 545.384 cm³ deficit, remaining budget, 0 hulls.
- #6 at [91, 108]: 2006 cells, 243.101 cm³ deficit, remaining budget, 0 hulls.
- #7 at [95, 298]: 94 cells, 9.735 cm³ deficit, remaining budget, 0 hulls.
- #8 at [182, 393]: 8 cells, 11.305 cm³ deficit, no 3x3, 0 hulls.
- #9 at [191, 391]: 4 cells, 1.120 cm³ deficit, no 3x3, 0 hulls.
- #10 at [195, 49]: 1 cells, 0.228 cm³ deficit, no 3x3, 0 hulls.
- #11 at [197, 52]: 2 cells, 0.383 cm³ deficit, no 3x3, 0 hulls.
back: 0/11 patches, 0 hulls; skipped 27 without a hit and 5 with d>80 mm. Before {'missing': 27, 'short_cells': 7925, 'max_short_mm': 312.9714, 'phantom_cells': 29, 'max_phantom_mm': 13.218}; after {'missing': 27, 'short_cells': 7925, 'max_short_mm': 312.9714, 'phantom_cells': 29, 'max_phantom_mm': 13.218}.

- #1 at [36, 125]: 2375 cells, 582.840 cm³ deficit, remaining budget, 0 hulls.
- #2 at [38, 125]: 1 cells, 0.210 cm³ deficit, no 3x3, 0 hulls.
- #3 at [39, 123]: 1 cells, 0.149 cm³ deficit, no 3x3, 0 hulls.
- #4 at [40, 167]: 18 cells, 1.847 cm³ deficit, remaining budget, 0 hulls.
- #5 at [54, 173]: 193 cells, 20.960 cm³ deficit, remaining budget, 0 hulls.
- #6 at [116, 165]: 223 cells, 28.127 cm³ deficit, remaining budget, 0 hulls.
- #7 at [211, 120]: 32 cells, 4.400 cm³ deficit, no 3x3, 0 hulls.
- #8 at [216, 183]: 6 cells, 1.297 cm³ deficit, no 3x3, 0 hulls.
- #9 at [216, 190]: 1 cells, 0.595 cm³ deficit, no 3x3, 0 hulls.
- #10 at [217, 111]: 5068 cells, 1975.518 cm³ deficit, no feasible cut, 0 hulls.
- #11 at [404, 188]: 2 cells, 0.215 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07dbdx1h5`. Separate package, not an alias.
