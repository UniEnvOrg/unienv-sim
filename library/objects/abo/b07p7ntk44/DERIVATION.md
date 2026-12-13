# ABO B07P7NTK44: amazon brand – stone & beam leila tufted leather armchair, sod

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

56 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 8 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 56 (budget 64). Lost through-rays and signed premature hits: 80 → 1. Baseline covered scan area 6.1637108 of 6.1772064 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,173,1,27,27,1,0.2235199939999999,80,50,keep
fine0,224,1,46,45,1,-0.3352799909999999,50,33,keep
fine0,230,1,3,3,1,0.3352799909999999,33,30,keep
fine0,174,1,29,49,2,0.49212496874999984,30,30,no_gain
fine0,181,1,29,49,2,0.5118099674999999,30,30,no_gain
fine0,188,1,29,49,2,0.5314949662499998,30,30,no_gain
fine0,195,1,29,49,2,0.5511799649999998,30,30,no_gain
fine0,202,1,29,49,2,0.5708649637499998,30,30,no_gain
fine0,209,1,29,49,2,0.5905499624999998,30,30,no_gain
fine0,216,1,29,49,2,0.6102349612499998,30,30,no_gain
fine0,223,1,29,49,2,0.6299199599999997,30,30,no_gain
fine0,230,1,29,49,2,0.6496049587499998,30,30,no_gain
fine0,237,1,29,49,2,0.6692899574999998,30,30,no_gain
fine0,251,1,29,49,2,0.7086599549999997,30,30,no_gain
fine0,258,1,29,49,2,0.7283449537499997,30,30,no_gain
fine0,265,1,29,49,2,0.7480299524999997,30,29,keep
fine0,174,1,29,54,2,0.49212496874999984,29,29,no_gain
fine0,181,1,29,54,2,0.5118099674999999,29,29,no_gain
fine0,188,1,29,54,2,0.5314949662499998,29,29,no_gain
fine0,195,1,29,54,2,0.5511799649999998,29,29,no_gain
fine0,202,1,29,54,2,0.5708649637499998,29,29,no_gain
fine0,209,1,29,54,2,0.5905499624999998,29,29,no_gain
fine0,216,1,29,54,2,0.6102349612499998,29,29,no_gain
fine0,223,1,29,54,2,0.6299199599999997,29,29,no_gain
fine0,230,1,29,54,2,0.6496049587499998,29,29,no_gain
fine0,237,1,29,54,2,0.6692899574999998,29,29,no_gain
fine0,251,1,29,54,2,0.7086599549999997,29,29,no_gain
fine0,258,1,29,54,2,0.7283449537499997,29,29,no_gain
fine0,231,1,5,4,1,-0.3352799909999999,29,21,keep
fine0,243,1,50,51,1,0.2235199939999999,21,15,keep
fine0,244,1,30,54,2,0.6889749562499998,15,15,no_gain
fine0,185,1,29,48,1,0.0,15,13,keep
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 1, "before": 13, "block": [31], "coverage": 1.0, "cuts": [{"axis": 1, "direction": "short", "hit": true, "initial": 0.4949303151406485, "k": 31, "miss": 0.0, "plane": 0.3352799909999999, "residual": 0.233738957, "u": 54}], "decision": "keep", "n": 55, "ray": ["fine0", 174, "1"], "size": 56}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
