# ABO B082VLWBGD: armchair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 47 → 1. Baseline covered scan area 12.5657381 of 12.6194058 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,140,1,9,9,1,-0.3299460059999999,47,47,no_gain
fine0,148,1,9,9,1,-0.21996400399999994,47,47,no_gain
fine0,153,1,9,9,1,0.3299460059999999,47,47,no_gain
fine0,156,1,9,9,1,-0.10998200199999997,47,47,no_gain
fine0,157,1,9,9,1,0.0,47,47,no_gain
fine0,158,1,9,9,1,0.10998200199999994,47,47,no_gain
fine0,159,1,9,9,1,0.21996400399999988,47,47,no_gain
coarse1,43,span,4,4,0,-0.1497075986,47,47,no_gain
coarse1,43,span,6,6,0,-0.1497075986,47,47,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 23, "before": 47, "block": [7, 9], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.6617526354747768, "k": 7, "miss": 0.0, "plane": -0.3299460059999999, "residual": 0.0, "u": 7}, {"axis": 1, "direction": "long", "hit": true, "initial": 1.0491892134670786, "k": 9, "miss": 0.0, "plane": -0.3299460059999999, "residual": 0.017712242, "u": 9}], "decision": "keep", "n": 48, "ray": ["fine0", 140, "1"], "size": 50}
{"after": 1, "before": 23, "block": [8, 11], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.6191611852982373, "k": 8, "miss": 0.0, "plane": 0.3299460059999999, "residual": 0.0, "u": 51}, {"axis": 1, "direction": "long", "hit": true, "initial": 0.9371320330568652, "k": 11, "miss": 0.0, "plane": 0.3299460059999999, "residual": 0.018073768, "u": 49}], "decision": "keep", "n": 50, "ray": ["fine0", 153, "1"], "size": 52}
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.


## seat-v1/A6 deficit fills; 52 unchanged existing pieces + 6 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 1/3 patches, 6 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 15993, 'max_short_mm': 26.3181, 'phantom_cells': 1039, 'max_phantom_mm': 156.8474}; after {'missing': 0, 'short_cells': 5, 'max_short_mm': 6.1293, 'phantom_cells': 1039, 'max_phantom_mm': 156.8474}.

- #1 at [67, 34]: 15988 cells, 3279.231 cm³ deficit, accepted, 6 hulls.
- #2 at [209, 35]: 2 cells, 0.271 cm³ deficit, no 3x3, 0 hulls.
- #3 at [210, 40]: 3 cells, 0.434 cm³ deficit, no 3x3, 0 hulls.
back: 0/3 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 4143, 'max_short_mm': 25.073, 'phantom_cells': 103, 'max_phantom_mm': 637.3869}; after {'missing': 0, 'short_cells': 4143, 'max_short_mm': 25.073, 'phantom_cells': 103, 'max_phantom_mm': 637.3869}.

- #1 at [33, 113]: 4141 cells, 1554.088 cm³ deficit, no feasible cut, 0 hulls.
- #2 at [153, 131]: 1 cells, 0.104 cm³ deficit, no 3x3, 0 hulls.
- #3 at [156, 130]: 1 cells, 0.103 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: pass, 1 residual horizontal events. Final proxy: 58 convex pieces. No motion or articulation claimed.
