# ABO B07B4MGBJD: gray brown long upholstered storage ottoman with short dark feet

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 30 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 39 → 44 (budget 64). Lost through-rays and signed premature hits: 34 → 15. Baseline covered scan area 4.4684150 of 4.4684150 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,70,0,14,14,1,-0.22536954599999998,34,34,no_gain
fine0,71,span,14,14,1,-0.15024636400000002,34,34,no_gain
fine0,72,span,14,14,1,-0.07512318200000001,34,34,no_gain
fine0,73,span,14,14,1,0.0,34,34,no_gain
fine0,74,span,14,14,1,0.07512318199999998,34,34,no_gain
fine0,75,span,14,14,1,0.15024636399999997,34,34,no_gain
fine0,76,span,14,14,1,0.22536954599999998,34,34,no_gain
fine1,70,span,14,14,0,-0.529113042,34,19,keep
fine0,70,0,14,39,1,-0.22536954599999998,19,19,no_gain
fine0,71,span,14,39,1,-0.15024636400000002,19,19,no_gain
fine0,72,span,14,39,1,-0.07512318200000001,19,19,no_gain
fine0,73,span,14,39,1,0.0,19,19,no_gain
fine0,74,span,14,39,1,0.07512318199999998,19,19,no_gain
fine0,75,span,14,39,1,0.15024636399999997,19,19,no_gain
fine0,76,span,14,39,1,0.22536954599999998,19,19,no_gain
fine0,71,span,22,21,1,-0.15024636400000002,19,19,no_gain
fine0,72,span,22,21,1,-0.07512318200000001,19,19,no_gain
fine0,73,span,22,21,1,0.0,19,19,no_gain
fine0,74,span,22,21,1,0.07512318199999998,19,19,no_gain
fine0,75,span,22,21,1,0.15024636399999997,19,19,no_gain
fine0,76,span,22,21,1,0.22536954599999998,19,19,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 18, "before": 19, "block": [14, 16], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.23807451613875738, "k": 14, "miss": 0.0, "plane": -0.22536954599999998, "residual": 0.0, "u": 39}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.2905321024320995, "k": 16, "miss": 0.0, "plane": 0.12932707149999997, "residual": 0.065496636, "u": 15}], "decision": "keep", "n": 40, "ray": ["fine0", 70, "0"], "size": 42}
{"after": 15, "before": 18, "block": [15, 24], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "long", "hit": false, "initial": 0.03720886570840813, "k": 15, "miss": 0.0, "plane": -0.15024636400000002, "residual": 0.0, "u": 44}, {"axis": 1, "direction": "long", "hit": false, "initial": 0.04157555088734988, "k": 24, "miss": 0.0, "plane": -0.15024636400000002, "residual": 0.0, "u": 21}], "decision": "keep", "n": 42, "ray": ["fine0", 71, "span"], "size": 44}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Scale chosen nearest category prior; listing and scan inconsistent. Choice S, multiplier ×1; storage ottoman, n=31. Log distances S 0.095503556, L dropped, P 0.34457858.

Proxy geometry is approximate; local detail and openings may differ.
