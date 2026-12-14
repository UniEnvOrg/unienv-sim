# ABO B07B4D6M8Q: rust accent chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

22 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 20 → 22 (budget 64). Lost through-rays and signed premature hits: 4 → 2. Baseline covered scan area 7.0026248 of 7.0026248 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,18,18,2,0.10559173559999997,4,4,no_gain
coarse0,0,span,15,15,2,0.10559173559999997,4,4,no_gain
coarse0,11,span,12,12,2,0.10559173559999997,4,4,no_gain
coarse0,11,span,17,17,2,0.10559173559999997,4,4,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 2, "before": 4, "block": [12, 17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.026712840896584544, "k": 12, "miss": 0.0, "plane": 0.10559173559999997, "residual": 0.0, "u": 12}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.026686891532428966, "k": 17, "miss": 0.0, "plane": 0.10559173559999997, "residual": 0.0, "u": 17}], "decision": "keep", "n": 20, "ray": ["coarse0", 11, "span"], "size": 22}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4fzkfk`. Separate package, not an alias.
