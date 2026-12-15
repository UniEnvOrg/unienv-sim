# ABO B07C9YVDHJ: amazon brand – rivet bowlyn mid-century modern wood tv media table stand, walnut

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 109 → 77. Baseline covered scan area 9.4556437 of 9.5832723 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,98,0,10,10,0,-0.41167617,109,109,no_gain
fine1,99,0,10,10,0,-0.27445078,109,109,no_gain
fine1,100,0,10,10,0,-0.13722539,109,109,no_gain
fine1,101,0,10,10,0,0.0,109,109,no_gain
fine1,102,0,10,10,0,0.13722538999999997,109,109,no_gain
fine1,103,0,10,10,0,0.27445077999999995,109,109,no_gain
fine1,104,0,10,10,0,0.41167617,109,109,no_gain
fine0,0,0,7,7,2,0.01524082575,109,105,keep
fine0,0,0,9,8,2,0.01524082575,105,97,keep
fine0,20,1,6,6,2,0.04572247725,97,91,keep
fine0,20,0,12,9,2,0.04572247725,91,81,keep
fine0,57,0,9,49,2,0.13716743174999999,81,80,keep
fine0,57,0,12,51,2,0.13716743174999999,80,78,keep
coarse0,1,span,1,1,2,0.0792522939,78,77,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.4684303087485588, "k": 17, "miss": 0.0, "plane": 0.22861238625000002, "residual": 0.468430301, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 98, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.46843037758900036, "k": 17, "miss": 0.0, "plane": -0.13722539, "residual": 0.468430339, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 100, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.4684304808496626, "k": 17, "miss": 0.0, "plane": 0.27445077999999995, "residual": 0.468430354, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 103, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 0, "direction": "long", "hit": true, "initial": 0.4684305152698834, "k": 17, "miss": 0.0, "plane": 0.41167617, "residual": 0.46843036, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 104, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.46843030874877295, "k": 17, "miss": 0.0, "plane": 0.45722477250000004, "residual": 0.468430279, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 203, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.4684303087487872, "k": 17, "miss": 0.0, "plane": 0.47246559824999995, "residual": 0.468430279, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 210, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0000000000000002, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.4684303087488015, "k": 17, "miss": 0.0, "plane": 0.48770642399999997, "residual": 0.468430277, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 217, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46840081545529755, "k": 17, "miss": 0.0, "plane": 0.003581885439984278, "residual": 0.468430348, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 221, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46839045484031283, "k": 17, "miss": 0.0, "plane": 0.0035767051324919197, "residual": 0.468430348, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 222, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683800942253281, "k": 17, "miss": 0.0, "plane": 0.0035715248249995613, "residual": 0.468430348, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 223, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.46843030874881575, "k": 17, "miss": 0.0, "plane": 0.5029472497499999, "residual": 0.468430273, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 224, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46839671449994463, "k": 17, "miss": 0.0, "plane": 0.0035798365029014456, "residual": 0.468430334, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 228, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46838635388496, "k": 17, "miss": 0.0, "plane": 0.0035746561954091427, "residual": 0.468430334, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 229, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683759932699752, "k": 17, "miss": 0.0, "plane": 0.0035694758879167288, "residual": 0.468430334, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 230, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.46843030874883, "k": 17, "miss": 0.0, "plane": 0.5181880755, "residual": 0.46843027, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 231, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683926135445919, "k": 17, "miss": 0.0, "plane": 0.003577787565818724, "residual": 0.468430321, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 235, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46838225292960706, "k": 17, "miss": 0.0, "plane": 0.00357260725832631, "residual": 0.468430321, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 236, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46837189231462245, "k": 17, "miss": 0.0, "plane": 0.0035674269508340073, "residual": 0.468430321, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 237, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.46842995504917795, "k": 17, "miss": 0.0, "plane": 0.53342890125, "residual": 0.468430268, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 238, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683988732042238, "k": 17, "miss": 0.0, "plane": 0.00358091893622825, "residual": 0.468430307, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 241, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46838851258923897, "k": 17, "miss": 0.0, "plane": 0.003575738628735836, "residual": 0.468430307, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 242, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46837815197425436, "k": 17, "miss": 0.0, "plane": 0.0035705583212435332, "residual": 0.468430307, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 243, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46836779135926965, "k": 17, "miss": 0.0, "plane": 0.003565378013751175, "residual": 0.468430307, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 244, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.46842585409382503, "k": 17, "miss": 0.0, "plane": 0.5486697269999999, "residual": 0.468430272, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 245, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4684051328638557, "k": 17, "miss": 0.0, "plane": 0.0035840503066378315, "residual": 0.468430294, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 247, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683947722488709, "k": 17, "miss": 0.0, "plane": 0.0035788699991454176, "residual": 0.468430294, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 248, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683844116338863, "k": 17, "miss": 0.0, "plane": 0.0035736896916531147, "residual": 0.468430294, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 249, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46837405101890145, "k": 17, "miss": 0.0, "plane": 0.0035685093841607007, "residual": 0.468430294, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 250, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46836369040391684, "k": 17, "miss": 0.0, "plane": 0.003563329076668398, "residual": 0.468430294, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 251, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.4684217531384722, "k": 17, "miss": 0.0, "plane": 0.56391055275, "residual": 0.468430271, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 252, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46841139252348746, "k": 17, "miss": 0.0, "plane": 0.0035871816770473575, "residual": 0.46843028, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 253, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46840103190850274, "k": 17, "miss": 0.0, "plane": 0.003582001369554999, "residual": 0.46843028, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 254, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.468390671293518, "k": 17, "miss": 0.0, "plane": 0.0035768210620626406, "residual": 0.46843028, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 255, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683803106785333, "k": 17, "miss": 0.0, "plane": 0.003571640754570282, "residual": 0.46843028, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 256, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683699500635486, "k": 17, "miss": 0.0, "plane": 0.0035664604470779238, "residual": 0.46843028, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 257, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.468359589448564, "k": 17, "miss": 0.0, "plane": 0.003561280139585621, "residual": 0.46843028, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 258, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46841765218311937, "k": 17, "miss": 0.0, "plane": 0.0035903130474568834, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 259, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46840729156813454, "k": 17, "miss": 0.0, "plane": 0.0035851327399644695, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 260, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46839693095315005, "k": 17, "miss": 0.0, "plane": 0.003579952432472222, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 261, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683865703381652, "k": 17, "miss": 0.0, "plane": 0.003574772124979808, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 262, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683762097231805, "k": 17, "miss": 0.0, "plane": 0.0035695918174874497, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 263, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.4683658491081959, "k": 17, "miss": 0.0, "plane": 0.0035644115099951468, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 264, "0"], "size": 56}
{"after": 77, "before": 77, "block": [17], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "axial", "hit": true, "initial": 0.46835548849321107, "k": 17, "miss": 0.0, "plane": 0.003559231202502733, "residual": 0.468430267, "u": 10}], "decision": "no_gain", "n": 55, "ray": ["fine1", 265, "0"], "size": 56}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07bvhl3sz`. The render and geometry use this listing’s own scan.
