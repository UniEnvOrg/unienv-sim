# ABO B07PSZHDMW: amazonbasics modern 5-tier ladder bookshelf organizer with solid rubber wood frame, walnut

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

49 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 6 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 43 → 49 (budget 64). Lost through-rays and signed premature hits: 85 → 10. Baseline covered scan area 2.8821642 of 2.8896594 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,33,span,9,9,2,0.9434034291000001,85,85,no_gain
coarse0,49,span,9,9,2,1.2816046584,85,85,no_gain
fine0,137,span,9,9,2,0.890003235,85,85,no_gain
fine0,144,span,9,9,2,0.9345033967499998,85,85,no_gain
fine0,151,span,9,9,2,0.9790035584999999,85,85,no_gain
fine0,158,span,9,9,2,1.02350372025,85,85,no_gain
fine0,166,span,9,9,2,1.068003882,85,85,no_gain
fine0,173,span,9,9,2,1.11250404375,85,85,no_gain
fine0,180,span,9,9,2,1.1570042055,85,85,no_gain
fine0,187,span,9,9,2,1.2015043672499999,85,85,no_gain
fine0,194,span,9,9,2,1.246004529,85,85,no_gain
fine0,202,span,9,9,2,1.29050469075,85,85,no_gain
fine0,209,span,9,9,2,1.3350048525,85,85,no_gain
fine0,216,span,9,9,2,1.3795050142499998,85,85,no_gain
fine0,223,span,9,9,2,1.4240051759999999,85,85,no_gain
coarse0,33,span,8,8,2,0.9434034291000001,85,85,no_gain
coarse0,49,span,8,8,2,1.2816046584,85,85,no_gain
fine0,137,span,8,8,2,0.890003235,85,85,no_gain
fine0,144,span,8,8,2,0.9345033967499998,85,85,no_gain
fine0,151,span,8,8,2,0.9790035584999999,85,85,no_gain
fine0,158,span,8,8,2,1.02350372025,85,85,no_gain
fine0,166,span,8,8,2,1.068003882,85,85,no_gain
fine0,173,span,8,8,2,1.11250404375,85,85,no_gain
fine0,180,span,8,8,2,1.1570042055,85,85,no_gain
fine0,187,span,8,8,2,1.2015043672499999,85,85,no_gain
fine0,194,span,8,8,2,1.246004529,85,85,no_gain
fine0,202,span,8,8,2,1.29050469075,85,85,no_gain
fine0,209,span,8,8,2,1.3350048525,85,85,no_gain
fine0,216,span,8,8,2,1.3795050142499998,85,85,no_gain
fine0,223,span,8,8,2,1.4240051759999999,85,85,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 74, "before": 85, "block": [8, 9], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.020795129999999995, "k": 8, "miss": 0.0, "plane": 0.024892003499999982, "residual": 0.0, "u": 8}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020584156442399415, "k": 9, "miss": 0.0, "plane": 0.024892003499999982, "residual": 0.0, "u": 9}], "decision": "keep", "n": 43, "ray": ["coarse0", 33, "span"], "size": 45}
{"after": 62, "before": 74, "block": [9, 11], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": false, "initial": 0.020795129999999995, "k": 9, "miss": 0.0, "plane": 0.9434034291000001, "residual": 0.0, "u": 46}, {"axis": 2, "direction": "long", "hit": false, "initial": 0.02058414241146478, "k": 11, "miss": 0.0, "plane": 0.9434034291000001, "residual": 0.0, "u": 44}], "decision": "keep", "n": 45, "ray": ["coarse0", 35, "span"], "size": 47}
{"after": 10, "before": 62, "block": [10, 13], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": false, "initial": 0.020795129999999995, "k": 10, "miss": 0.0, "plane": 0.09956801399999998, "residual": 0.0, "u": 50}, {"axis": 1, "direction": "short", "hit": false, "initial": 0.020584154866607918, "k": 13, "miss": 0.0, "plane": 0.09956801399999998, "residual": 0.0, "u": 48}], "decision": "keep", "n": 47, "ray": ["coarse0", 49, "span"], "size": 49}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b07pmk78r8`. Built from own scan with independently fitted collider.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
