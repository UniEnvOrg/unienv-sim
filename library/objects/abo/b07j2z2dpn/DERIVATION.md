# ABO B07J2Z2DPN: amazon brand – rivet brooke contemporary mid-century modern tufted leather sofa couch, cognac

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 21 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 187 → 1. Baseline covered scan area 11.8174232 of 11.8174232 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,115,1,25,25,1,0.0,187,180,keep
fine0,115,1,26,49,1,0.0,180,,degenerate
fine0,173,1,26,49,1,0.4158863799999998,180,172,keep
fine0,168,1,25,48,1,-0.6238295699999998,172,158,keep
coarse1,0,span,1,1,0,-0.38316321539999987,158,142,keep
fine0,175,1,27,53,1,-0.6238295699999998,142,,degenerate
fine0,176,1,27,53,1,-0.4158863799999999,142,143,no_gain
fine0,177,1,27,53,1,-0.20794318999999994,142,142,no_gain
fine1,21,0,2,55,0,-0.2736880109999999,142,115,keep
fine0,115,1,29,50,2,0.3390763984999999,115,104,keep
coarse1,11,span,8,6,0,0.3193026794999998,104,98,keep
coarse1,11,span,10,7,0,0.3193026794999998,98,78,keep
fine0,174,1,33,51,1,0.6238295699999998,78,73,keep
fine0,115,1,32,59,2,0.3390763984999999,73,,degenerate
fine0,122,1,32,59,2,0.3590220689999999,73,73,no_gain
fine0,157,1,32,59,2,0.4587504214999998,73,73,no_gain
fine0,164,1,32,59,2,0.4786960919999998,73,73,no_gain
fine0,171,1,32,59,2,0.4986417624999998,73,73,no_gain
fine0,178,1,32,59,2,0.5185874329999999,73,73,no_gain
fine0,185,1,32,59,2,0.5385331034999997,73,73,no_gain
fine0,192,1,32,59,2,0.5584787739999998,73,73,no_gain
fine0,199,1,32,59,2,0.5784244444999997,73,73,no_gain
fine0,206,1,32,59,2,0.5983701149999998,73,73,no_gain
fine0,213,1,32,59,2,0.6183157854999997,73,73,no_gain
fine0,220,1,32,59,2,0.6382614559999997,73,73,no_gain
fine0,227,1,32,59,2,0.6582071264999997,73,73,no_gain
fine0,234,1,32,59,2,0.6781527969999998,73,73,no_gain
fine0,181,1,34,65,2,0.5185874329999999,73,73,no_gain
fine0,188,1,34,65,2,0.5385331034999997,73,73,no_gain
fine0,195,1,34,65,2,0.5584787739999998,73,73,no_gain
fine0,202,1,34,65,2,0.5784244444999997,73,73,no_gain
fine0,209,1,34,65,2,0.5983701149999998,73,73,no_gain
fine0,216,1,34,65,2,0.6183157854999997,73,73,no_gain
fine0,223,1,34,65,2,0.6382614559999997,73,73,no_gain
fine0,230,1,34,65,2,0.6582071264999997,73,73,no_gain
fine0,237,1,34,65,2,0.6781527969999998,73,73,no_gain
fine0,244,1,34,65,2,0.6980984674999997,73,73,no_gain
fine1,56,0,56,47,0,-0.2736880109999999,73,65,keep
coarse1,12,span,11,63,2,0.07180441379999997,65,65,no_gain
coarse1,12,span,9,61,2,0.07180441379999997,65,65,no_gain
depth+z,5853,early,30,75,0,0.0557733937991266,21835,20213,keep
depth+z,93069,early,4,2,0,-0.0756924630131004,20215,18695,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 31, "before": 65, "block": [30], "coverage": 0.9999999999999999, "cuts": [{"axis": 2, "direction": "short", "hit": true, "initial": 0.8278940833475579, "k": 30, "miss": 0.0, "plane": 0.3390763984999999, "residual": 0.0, "u": 53}], "decision": "keep", "n": 58, "ray": ["fine0", 115, "1"], "size": 59}
{"after": 21, "before": 31, "block": [34], "coverage": 0.9999999999999999, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.5353019046202377, "k": 34, "miss": 0.0, "plane": 0.5185874329999999, "residual": 0.236902966, "u": 64}], "decision": "keep", "n": 59, "ray": ["fine0", 180, "1"], "size": 60}
{"after": 11, "before": 21, "block": [36], "coverage": 0.9999999999999999, "cuts": [{"axis": 0, "direction": "axial", "hit": true, "initial": 0.5287809584595947, "k": 36, "miss": 0.0, "plane": -0.18406282939921587, "residual": 0.245303642, "u": 65}], "decision": "keep", "n": 60, "ray": ["fine0", 181, "1"], "size": 61}
{"after": 1, "before": 11, "block": [29], "coverage": 0.9999999999999999, "cuts": [{"axis": 0, "direction": "axial", "hit": true, "initial": 0.5278168433461894, "k": 29, "miss": 0.0, "plane": -0.1893878640859643, "residual": 0.244451068, "u": 52}], "decision": "keep", "n": 61, "ray": ["fine0", 175, "1"], "size": 62}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z early 1415.54 cm² (7.551%), +z early 1243.99 cm² (6.636%), +x early 561.82 cm² (4.453%), +x early 548.34 cm² (4.347%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
