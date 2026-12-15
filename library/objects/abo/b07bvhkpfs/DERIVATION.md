# ABO B07BVHKPFS: amazon brand – rivet bowlyn mid-century modern wood tv media table stand, walnut

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 bounded convex pieces. Connected components subdivided by 20 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 42 → 44 (budget 64). Lost through-rays and signed premature hits: 70 → 67. Baseline covered scan area 6.9140268 of 6.9240363 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,203,0,12,12,0,-0.48785442599999995,70,70,no_gain
fine1,204,0,12,12,0,-0.32523628400000004,70,70,no_gain
fine1,205,0,12,12,0,-0.16261814200000002,70,70,no_gain
fine1,206,0,12,12,0,0.0,70,70,no_gain
fine1,207,0,12,12,0,0.16261814199999997,70,70,no_gain
fine1,208,0,12,12,0,0.32523628399999993,70,70,no_gain
fine1,209,0,12,12,0,0.48785442599999995,70,70,no_gain
fine0,0,1,6,6,1,-0.144158694,70,69,keep
fine0,0,0,5,5,1,-0.144158694,69,67,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.456872024277124, "k": 14, "miss": 0.0, "plane": -0.48785442599999995, "residual": 0.456867306, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 203, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.4568718817565848, "k": 14, "miss": 0.0, "plane": -0.32523628400000004, "residual": 0.456867278, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 204, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.45687011222604273, "k": 14, "miss": 0.0, "plane": -0.16261814200000002, "residual": 0.456867295, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 205, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 0.9999999999793889, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.45686300088814724, "k": 14, "miss": 0.0, "plane": 0.0, "residual": 0.456858258, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 206, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.4568558895502517, "k": 14, "miss": 0.0, "plane": 0.16261814199999997, "residual": 0.456872087, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 207, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.456847276937749, "k": 14, "miss": 0.0, "plane": 0.32523628399999993, "residual": 0.456867277, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 208, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.4568382098418047, "k": 14, "miss": 0.0, "plane": 0.48785442599999995, "residual": 0.456867306, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 209, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.45683458997430915, "k": 14, "miss": 0.0, "plane": 0.00930615495687731, "residual": 0.456878136, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 242, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.45683033005912055, "k": 14, "miss": 0.0, "plane": 0.009307545873376621, "residual": 0.456877248, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 249, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.45682607014393206, "k": 14, "miss": 0.0, "plane": 0.009308936789875988, "residual": 0.456876361, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 256, "0"], "size": 45}
{"after": 67, "before": 67, "block": [14], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.45682181022874363, "k": 14, "miss": 0.0, "plane": 0.009310327706375465, "residual": 0.456875474, "u": 12}], "decision": "no_gain", "n": 44, "ray": ["fine1", 263, "0"], "size": 45}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07bvhl3sz`. The render and geometry use this listing’s own scan.
