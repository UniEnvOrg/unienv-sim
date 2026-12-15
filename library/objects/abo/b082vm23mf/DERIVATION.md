# ABO B082VM23MF: amazon brand – rivet brooke contemporary mid-century modern tufted velvet living room chair, teal

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 14 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 35 → 49 (budget 64). Lost through-rays and signed premature hits: 135 → 1. Baseline covered scan area 7.2629816 of 7.2629816 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,56,span,5,5,0,-0.263922528,135,117,keep
fine1,56,span,2,2,0,-0.263922528,117,117,no_gain
fine1,167,0,2,2,0,0.263922528,117,117,no_gain
fine1,169,0,2,2,0,-0.175948352,117,116,keep
fine1,161,0,4,3,0,-0.263922528,116,113,keep
fine1,167,0,5,40,0,0.263922528,113,106,keep
fine1,62,0,3,38,0,0.263922528,106,104,keep
fine1,174,0,10,36,0,0.263922528,104,89,keep
fine1,168,0,6,41,2,0.493645,89,34,keep
fine1,168,0,2,37,2,0.493645,34,34,no_gain
fine1,175,0,2,37,2,0.5133908,34,34,no_gain
fine1,182,0,2,37,2,0.5331366,34,34,no_gain
fine1,189,0,2,37,2,0.5528824,34,34,no_gain
fine1,196,0,2,37,2,0.5726281999999999,34,34,no_gain
fine1,203,0,2,37,2,0.592374,34,34,no_gain
fine1,210,0,2,37,2,0.6121197999999999,34,34,no_gain
fine1,217,0,2,37,2,0.6318655999999999,34,34,no_gain
fine1,224,0,2,37,2,0.6516114,34,34,no_gain
fine1,231,0,2,37,2,0.6713572,34,34,no_gain
fine1,238,0,2,37,2,0.691103,34,34,no_gain
fine1,245,0,2,37,2,0.7108488,34,34,no_gain
fine1,252,0,2,37,2,0.7305946,34,34,no_gain
fine1,259,0,2,37,2,0.7503403999999999,34,34,no_gain
fine1,266,0,2,37,2,0.7700861999999999,34,34,no_gain
fine1,174,0,8,42,2,0.493645,34,22,keep
fine0,54,0,22,14,1,0.17888172199999994,22,21,keep
fine0,54,0,24,15,1,0.17888172199999994,21,19,keep
fine0,50,0,42,32,1,-0.178881722,19,18,keep
fine0,50,0,39,29,1,-0.178881722,18,16,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 1, "before": 16, "block": [2, 5], "coverage": 0.9999999999999999, "cuts": [{"axis": 0, "direction": "short", "hit": true, "initial": 0.4558718223563546, "k": 2, "miss": 0.0, "plane": -0.263922528, "residual": 0.076406912, "u": 37}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.4964924611431045, "k": 5, "miss": 0.0, "plane": 0.493645, "residual": 0.0, "u": 39}], "decision": "keep", "n": 47, "ray": ["fine1", 168, "0"], "size": 49}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b082vmmbjy`. The render and geometry use this listing’s own scan.
